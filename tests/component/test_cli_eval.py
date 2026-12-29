"""Component tests for the ``bloodclaw eval run`` CLI entry point."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).parents[2]
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "traces"


def _run_cli(
    *args: str,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    process_env = {"PYTHONPATH": str(REPO_ROOT / "src"), "PATH": "/usr/bin:/bin"}
    if env is not None:
        process_env.update(env)
    return subprocess.run(
        [sys.executable, "-m", "bloodclaw.cli", *args],
        capture_output=True,
        text=True,
        cwd=cwd or REPO_ROOT,
        env=process_env,
    )


class CliEvalTests(unittest.TestCase):
    def test_eval_run_passes_on_shipped_suite(self) -> None:
        result = _run_cli("eval", "run", "--suite", str(FIXTURES))
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("3/3 fixtures passed", result.stdout)

    def test_eval_run_json_format(self) -> None:
        result = _run_cli("eval", "run", "--suite", str(FIXTURES), "--format", "json")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertTrue(report["passed"])
        self.assertEqual(len(report["cases"]), 3)

    def test_eval_run_fails_on_empty_suite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = _run_cli("eval", "run", "--suite", tmp)
            self.assertEqual(result.returncode, 1)
            self.assertIn("fixture_error", result.stderr)

    def test_eval_run_fails_on_missing_suite(self) -> None:
        result = _run_cli("eval", "run", "--suite", "/nonexistent/path")
        self.assertEqual(result.returncode, 1)

    def test_eval_run_fails_on_broken_fixture(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "broken.json").write_text("{invalid", encoding="utf-8")
            result = _run_cli("eval", "run", "--suite", tmp)
            self.assertEqual(result.returncode, 1)
            self.assertIn("fixture_error", result.stderr)

    def test_eval_run_fails_on_modified_expectation(self) -> None:
        """A modified expected value in a temp copy must produce exit 1."""
        with tempfile.TemporaryDirectory() as tmp:
            for source in FIXTURES.glob("*.json"):
                data = json.loads(source.read_text(encoding="utf-8"))
                if source.name == "01_runtime_info.json":
                    data["expects"]["response_contains"] = ["DOES NOT EXIST"]
                Path(tmp, source.name).write_text(json.dumps(data), encoding="utf-8")
            result = _run_cli("eval", "run", "--suite", tmp)
            self.assertEqual(result.returncode, 1)
            self.assertIn("FAIL", result.stdout)

    def test_eval_run_default_suite_from_repo_root(self) -> None:
        result = _run_cli("eval", "run")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)

    def test_default_suite_works_from_foreign_cwd(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = _run_cli("eval", "run", cwd=Path(tmp))

        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("3/3 fixtures passed", result.stdout)

    def test_env_suite_relative_rejected(self) -> None:
        result = _run_cli(
            "eval",
            "run",
            env={"BLOODCLAW_EVAL_SUITE": "tests/fixtures/traces"},
        )

        self.assertEqual(result.returncode, 1)
        self.assertIn("suite_not_found", result.stderr)

    def test_env_suite_absolute_works(self) -> None:
        result = _run_cli(
            "eval",
            "run",
            env={"BLOODCLAW_EVAL_SUITE": str(FIXTURES)},
        )

        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("3/3 fixtures passed", result.stdout)

    def test_suite_argument_precedes_env(self) -> None:
        result = _run_cli(
            "eval",
            "run",
            "--suite",
            str(FIXTURES),
            env={"BLOODCLAW_EVAL_SUITE": "relative/is/ignored"},
        )

        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)

    def test_invalid_fixture_name_is_clean_cli_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / ("x" * 129 + ".json")
            target.write_bytes((FIXTURES / "01_runtime_info.json").read_bytes())
            result = _run_cli("eval", "run", "--suite", tmp)

        self.assertEqual(result.returncode, 1)
        self.assertIn("invalid_session_id", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_invalid_regex_is_clean_cli_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data = json.loads((FIXTURES / "01_runtime_info.json").read_text())
            data["expects"] = {"response_matches": ["["]}
            Path(tmp, "bad-regex.json").write_text(json.dumps(data))
            result = _run_cli("eval", "run", "--suite", tmp)

        self.assertEqual(result.returncode, 1)
        self.assertIn("invalid_regex", result.stderr)
        self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
