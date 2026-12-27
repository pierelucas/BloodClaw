"""Component tests for fixture validation and deterministic replay."""

from __future__ import annotations

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import bloodclaw.eval.replay as replay_module
from bloodclaw.eval.replay import (
    FixtureError,
    load_fixture,
    load_suite,
    replay_fixture,
    run_suite,
)
from bloodclaw.tools.runtime_info import RuntimeInfoHandler

FIXTURES = Path(__file__).parents[1] / "fixtures" / "traces"


class _Registry:
    def __init__(self) -> None:
        handler = RuntimeInfoHandler()
        self._handlers = {handler.name: handler}

    def get(self, name: str) -> object | None:
        return self._handlers.get(name)

    def definitions(self) -> list[dict[str, object]]:
        return [
            h.definition() for h in self._handlers.values() if hasattr(h, "definition")
        ]


def _write(tmp: Path, name: str, data: dict) -> Path:
    path = tmp / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _minimal_fixture() -> dict:
    return {
        "model_name": "mock",
        "turns": [
            {
                "user_input": "Hi",
                "steps": [{"response": {"text": "Hello", "finished": True}}],
            }
        ],
        "expects": {"response_contains": ["Hello"]},
    }


class FixtureValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def test_valid_minimal_fixture_loads(self) -> None:
        path = _write(self.tmp, "ok.json", _minimal_fixture())
        fixture = load_fixture(path)
        self.assertEqual(fixture.model_name, "mock")
        self.assertEqual(len(fixture.turns), 1)

    def test_empty_turns_rejected(self) -> None:
        data = _minimal_fixture()
        data["turns"] = []
        path = _write(self.tmp, "bad.json", data)
        with self.assertRaises(FixtureError) as ctx:
            load_fixture(path)
        self.assertIn("turns", str(ctx.exception))

    def test_missing_expects_rejected(self) -> None:
        data = _minimal_fixture()
        del data["expects"]
        path = _write(self.tmp, "bad.json", data)
        with self.assertRaises(FixtureError) as ctx:
            load_fixture(path)
        self.assertIn("expects", str(ctx.exception))

    def test_empty_expects_rejected(self) -> None:
        data = _minimal_fixture()
        data["expects"] = {}
        path = _write(self.tmp, "bad.json", data)
        with self.assertRaises(FixtureError) as ctx:
            load_fixture(path)
        self.assertIn("expects", str(ctx.exception))

    def test_unknown_top_level_key_rejected(self) -> None:
        data = _minimal_fixture()
        data["unknown_field"] = True
        path = _write(self.tmp, "bad.json", data)
        with self.assertRaises(FixtureError) as ctx:
            load_fixture(path)
        self.assertIn("unknown_keys", str(ctx.exception))

    def test_unknown_expectation_key_rejected(self) -> None:
        data = _minimal_fixture()
        data["expects"]["unknown_expectation"] = "x"
        path = _write(self.tmp, "bad.json", data)
        with self.assertRaises(FixtureError) as ctx:
            load_fixture(path)
        self.assertIn("unknown_keys", str(ctx.exception))

    def test_empty_string_expectation_rejected(self) -> None:
        data = _minimal_fixture()
        data["expects"]["response_contains"] = [""]
        path = _write(self.tmp, "bad.json", data)
        with self.assertRaises(FixtureError) as ctx:
            load_fixture(path)
        self.assertIn("empty_or_not_a_string", str(ctx.exception))

    def test_vacuous_min_tool_calls_rejected(self) -> None:
        data = _minimal_fixture()
        data["expects"]["min_tool_calls"] = 0
        path = _write(self.tmp, "bad.json", data)
        with self.assertRaises(FixtureError) as ctx:
            load_fixture(path)
        self.assertIn("vacuous_or_negative", str(ctx.exception))

    def test_contradictory_count_bounds_rejected(self) -> None:
        data = _minimal_fixture()
        data["expects"]["min_tool_calls"] = 5
        data["expects"]["max_tool_calls"] = 2
        path = _write(self.tmp, "bad.json", data)
        with self.assertRaises(FixtureError) as ctx:
            load_fixture(path)
        self.assertIn("contradictory_count_bounds", str(ctx.exception))

    def test_empty_suite_rejected(self) -> None:
        with self.assertRaises(FixtureError) as ctx:
            load_suite(self.tmp)
        self.assertIn("empty_suite", str(ctx.exception))

    def test_nonexistent_suite_rejected(self) -> None:
        with self.assertRaises(FixtureError) as ctx:
            load_suite(self.tmp / "nonexistent")
        self.assertIn("not_a_directory", str(ctx.exception))

    def test_invalid_json_rejected(self) -> None:
        path = self.tmp / "bad.json"
        path.write_text("{not json", encoding="utf-8")
        with self.assertRaises(FixtureError) as ctx:
            load_fixture(path)
        self.assertIn("unreadable", str(ctx.exception))

    def test_invalid_regex_rejected(self) -> None:
        data = _minimal_fixture()
        data["expects"] = {"response_matches": ["["]}
        path = _write(self.tmp, "bad-regex.json", data)

        with self.assertRaises(FixtureError) as ctx:
            load_fixture(path)

        self.assertEqual(ctx.exception.reason, "invalid_regex")

    def test_invalid_fixture_session_name_rejected(self) -> None:
        path = _write(self.tmp, "x" * 129 + ".json", _minimal_fixture())

        with self.assertRaises(FixtureError) as ctx:
            load_fixture(path)

        self.assertEqual(ctx.exception.reason, "invalid_session_id")
        self.assertIn("<fixture>", str(ctx.exception))


class ReplayTests(unittest.IsolatedAsyncioTestCase):
    async def test_all_shipped_fixtures_pass(self) -> None:
        outcomes = await run_suite(FIXTURES, _Registry())
        self.assertTrue(outcomes, "suite must not be empty")
        for outcome in outcomes:
            self.assertTrue(
                outcome.passed,
                f"{outcome.fixture}: {outcome.failures}",
            )

    async def test_replay_records_session_ids(self) -> None:
        fixtures = load_suite(FIXTURES)
        target = next(f for f in fixtures if f.name == "01_runtime_info.json")

        outcome = await replay_fixture(target, _Registry())

        self.assertTrue(outcome.passed, outcome.failures)
        self.assertEqual(outcome.session_ids, (target.name,))
        assert outcome.turn_result is not None
        self.assertEqual(outcome.turn_result.session_id, target.name)

    async def test_replay_normalizes_fixture_session_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(Path(tmp), "  session.json  ", _minimal_fixture())
            fixture = load_fixture(path)

            outcome = await replay_fixture(fixture, _Registry())

        self.assertTrue(outcome.passed, outcome.failures)
        self.assertEqual(outcome.session_ids, ("session.json",))
        assert outcome.turn_result is not None
        self.assertEqual(outcome.turn_result.session_id, "session.json")

    async def test_replay_rejects_session_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(Path(tmp), "session.json", _minimal_fixture())
            fixture = load_fixture(path)
            real_run_turn = replay_module.run_turn

            async def wrong_session(*args, **kwargs):
                result = await real_run_turn(*args, **kwargs)
                return replace(result, session_id="wrong")

            with patch.object(replay_module, "run_turn", new=wrong_session):
                outcome = await replay_module.replay_fixture(fixture, _Registry())

        self.assertFalse(outcome.passed)
        self.assertTrue(
            any("session_mismatch" in failure for failure in outcome.failures),
            outcome.failures,
        )

    async def test_determinism_same_fixture_twice(self) -> None:
        fixtures = load_suite(FIXTURES)
        target = next(f for f in fixtures if f.name == "01_runtime_info.json")
        first = await replay_fixture(target, _Registry())
        second = await replay_fixture(target, _Registry())
        self.assertTrue(first.passed)
        self.assertTrue(second.passed)
        self.assertEqual(first.failures, second.failures)
        assert first.turn_result is not None
        assert second.turn_result is not None
        self.assertEqual(first.turn_result.responses, second.turn_result.responses)
        self.assertEqual(
            [(c.name, c.arguments) for c in first.turn_result.tool_calls],
            [(c.name, c.arguments) for c in second.turn_result.tool_calls],
        )

    async def test_locked_tool_fixture_proves_zero_execution(self) -> None:
        fixtures = load_suite(FIXTURES)
        target = next(f for f in fixtures if f.name == "02_locked_tool.json")
        outcome = await replay_fixture(target, _Registry())
        self.assertTrue(outcome.passed, outcome.failures)
        assert outcome.turn_result is not None
        self.assertFalse(outcome.turn_result.tool_results[0].success)
        self.assertEqual(
            outcome.turn_result.tool_results[0].error, "tool_not_available"
        )

    async def test_modified_expectation_fails(self) -> None:
        """Changing an expected value in a copy must produce a failure."""
        with tempfile.TemporaryDirectory() as tmp:
            data = json.loads(
                (FIXTURES / "01_runtime_info.json").read_text(encoding="utf-8")
            )
            data["expects"]["response_contains"] = ["THIS TEXT DOES NOT EXIST"]
            modified = Path(tmp) / "modified.json"
            modified.write_text(json.dumps(data), encoding="utf-8")
            fixture = load_fixture(modified)
            outcome = await replay_fixture(fixture, _Registry())
            self.assertFalse(outcome.passed)
            self.assertTrue(
                any("response_contains" in f for f in outcome.failures),
                outcome.failures,
            )

    async def test_empty_run_fails_each_shipped_fixture(self) -> None:
        """Every shipped fixture must fail at least one check on an empty run.

        An empty run means the model immediately finishes without text or
        tool calls. This proves no fixture is vacuous.
        """

        class _EmptyModel:
            async def complete(self, messages, tools):
                from bloodclaw.core.turn import ModelResponse

                return ModelResponse(finished=True)

        from bloodclaw.core.turn import SystemClock, TurnInput, run_turn
        from bloodclaw.eval.replay import _check_expectations

        fixtures = load_suite(FIXTURES)
        for fixture in fixtures:
            with self.subTest(fixture=fixture.name):
                empty_result = await run_turn(
                    TurnInput(user_input="x", session_id="empty"),
                    _EmptyModel(),
                    _Registry(),
                    SystemClock(),
                )
                failures = _check_expectations(fixture, empty_result)
                self.assertTrue(
                    failures,
                    f"{fixture.name} is vacuous: passes on an empty run",
                )


if __name__ == "__main__":
    unittest.main()
