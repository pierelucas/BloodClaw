"""Deterministic trace replay through the real agent loop.

Loads JSON trace fixtures, validates them fail-closed, replays each through
the real turn loop with a scripted model adapter, and checks declarative
expectations against the recorded dispatch list. Exit code 0 iff every
check of every case passes; otherwise 1.
"""

from __future__ import annotations

import json
import re
from contextlib import ExitStack
from dataclasses import dataclass, field
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Any, NoReturn

from bloodclaw.core.turn import (
    ModelResponse,
    ToolCall,
    ToolRegistry,
    ToolResult,
    TurnInput,
    TurnResult,
    run_turn,
    validate_session_id,
)

# --- Fixture schema keys (fail-closed: unknown keys are rejected) ---

_TOP_LEVEL_KEYS = frozenset({"model_name", "turns", "expects"})
_TURN_KEYS = frozenset({"user_input", "steps"})
_STEP_KEYS = frozenset({"response"})
_RESPONSE_KEYS = frozenset({"text", "tool_calls", "finished"})
_TOOL_CALL_KEYS = frozenset({"call_id", "name", "arguments"})

_EXPECTATION_KEYS = frozenset(
    {
        "response_contains",
        "response_not_contains",
        "response_matches",
        "tools_used",
        "tools_not_used",
        "max_tool_calls",
        "min_tool_calls",
        "all_tools_succeeded",
        "tool_arguments_contain",
        "tool_results_contain",
        "exact_tool_calls",
    }
)

_STRING_LIST_EXPECTATIONS = frozenset(
    {
        "response_contains",
        "response_not_contains",
        "response_matches",
        "tools_used",
        "tools_not_used",
    }
)


class FixtureError(ValueError):
    """A fixture failed fail-closed validation."""

    def __init__(self, fixture: str, field_name: str, reason: str) -> None:
        super().__init__(f"{fixture}: {field_name}: {reason}")
        self.fixture = fixture
        self.field = field_name
        self.reason = reason


_DEFAULT_SUITE_RESOURCE = "bloodclaw.eval/default_suite"


def _default_suite_resource() -> Traversable:
    """Return the packaged suite resource or fail closed."""
    try:
        resource = resources.files("bloodclaw.eval").joinpath("default_suite")
        if not resource.is_dir():
            raise FixtureError(str(resource), "<suite>", "suite_not_found")
        return resource
    except FixtureError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise FixtureError(
            _DEFAULT_SUITE_RESOURCE, "<suite>", "suite_not_found"
        ) from exc


def resolve_default_suite(stack: ExitStack | None = None) -> Path:
    """Resolve the packaged default suite without using the CWD.

    Callers processing a zipped resource pass an ``ExitStack`` so the
    extracted directory remains alive until replay has finished.
    """
    resource = _default_suite_resource()
    if stack is not None:
        try:
            return stack.enter_context(resources.as_file(resource))
        except Exception as exc:  # noqa: BLE001
            raise FixtureError(str(resource), "<suite>", "suite_not_found") from exc
    if isinstance(resource, Path):
        return resource
    raise FixtureError(str(resource), "<suite>", "suite_not_found")


@dataclass(frozen=True)
class ScriptedStep:
    """One scripted model response within a turn."""

    text: str | None = None
    tool_calls: tuple[ToolCall, ...] = ()
    finished: bool = False


@dataclass(frozen=True)
class ScriptedTurn:
    """One scripted turn: user input plus the model's scripted steps."""

    user_input: str
    steps: tuple[ScriptedStep, ...]


@dataclass(frozen=True)
class Expectations:
    """Declarative expectations checked against the recorded turn result."""

    response_contains: tuple[str, ...] = ()
    response_not_contains: tuple[str, ...] = ()
    response_matches: tuple[str, ...] = ()
    tools_used: tuple[str, ...] = ()
    tools_not_used: tuple[str, ...] = ()
    max_tool_calls: int | None = None
    min_tool_calls: int | None = None
    all_tools_succeeded: bool | None = None
    tool_arguments_contain: tuple[dict[str, Any], ...] = ()
    tool_results_contain: tuple[dict[str, Any], ...] = ()
    exact_tool_calls: tuple[dict[str, Any], ...] | None = None


@dataclass(frozen=True)
class Fixture:
    """A validated trace fixture."""

    name: str
    model_name: str
    turns: tuple[ScriptedTurn, ...]
    expects: Expectations


@dataclass
class ReplayOutcome:
    """Result of replaying one fixture."""

    fixture: str
    passed: bool
    failures: list[str] = field(default_factory=list)
    turn_result: TurnResult | None = None
    session_ids: tuple[str, ...] = ()


# --- Fail-closed fixture validation ---


def _reject(fixture: str, field_name: str, reason: str) -> NoReturn:
    raise FixtureError(fixture, field_name, reason)


def _check_keys(
    fixture: str,
    obj: dict[str, Any],
    allowed: frozenset[str],
    context: str,
) -> None:
    unknown = set(obj) - allowed
    if unknown:
        _reject(fixture, context, f"unknown_keys:{sorted(unknown)}")


def _parse_tool_call(fixture: str, raw: Any, context: str) -> ToolCall:
    if not isinstance(raw, dict):
        _reject(fixture, context, "not_an_object")
    _check_keys(fixture, raw, _TOOL_CALL_KEYS, context)
    call_id = raw.get("call_id")
    name = raw.get("name")
    arguments = raw.get("arguments", {})
    if not isinstance(call_id, str) or not call_id:
        _reject(fixture, context, "invalid_call_id")
    if not isinstance(name, str) or not name:
        _reject(fixture, context, "invalid_name")
    if not isinstance(arguments, dict):
        _reject(fixture, context, "invalid_arguments")
    return ToolCall(call_id=call_id, name=name, arguments=arguments)


def _parse_step(fixture: str, raw: Any, context: str) -> ScriptedStep:
    if not isinstance(raw, dict):
        _reject(fixture, context, "not_an_object")
    _check_keys(fixture, raw, _STEP_KEYS, context)
    response = raw.get("response")
    if not isinstance(response, dict):
        _reject(fixture, context, "missing_response")
    _check_keys(fixture, response, _RESPONSE_KEYS, f"{context}.response")
    text = response.get("text")
    if text is not None and not isinstance(text, str):
        _reject(fixture, f"{context}.response.text", "not_a_string")
    finished = response.get("finished", False)
    if not isinstance(finished, bool):
        _reject(fixture, f"{context}.response.finished", "not_a_bool")
    raw_calls = response.get("tool_calls", [])
    if not isinstance(raw_calls, list):
        _reject(fixture, f"{context}.response.tool_calls", "not_a_list")
    calls = tuple(
        _parse_tool_call(fixture, c, f"{context}.response.tool_calls[{i}]")
        for i, c in enumerate(raw_calls)
    )
    return ScriptedStep(text=text, tool_calls=calls, finished=finished)


def _parse_turn(fixture: str, raw: Any, index: int) -> ScriptedTurn:
    context = f"turns[{index}]"
    if not isinstance(raw, dict):
        _reject(fixture, context, "not_an_object")
    _check_keys(fixture, raw, _TURN_KEYS, context)
    user_input = raw.get("user_input")
    if not isinstance(user_input, str) or not user_input:
        _reject(fixture, f"{context}.user_input", "empty_or_missing")
    raw_steps = raw.get("steps")
    if not isinstance(raw_steps, list) or not raw_steps:
        _reject(fixture, f"{context}.steps", "empty_or_missing")
    steps = tuple(
        _parse_step(fixture, s, f"{context}.steps[{i}]")
        for i, s in enumerate(raw_steps)
    )
    return ScriptedTurn(user_input=user_input, steps=steps)


def _parse_string_list(
    fixture: str,
    expects: dict[str, Any],
    key: str,
) -> tuple[str, ...]:
    raw = expects.get(key, [])
    if not isinstance(raw, list):
        _reject(fixture, f"expects.{key}", "not_a_list")
    for i, item in enumerate(raw):
        if not isinstance(item, str) or not item:
            _reject(fixture, f"expects.{key}[{i}]", "empty_or_not_a_string")
    return tuple(raw)


def _parse_int(
    fixture: str,
    expects: dict[str, Any],
    key: str,
) -> int | None:
    raw: Any = expects.get(key)
    if raw is None:
        return None
    if not isinstance(raw, int) or isinstance(raw, bool):
        _reject(fixture, f"expects.{key}", "not_an_int")
    return int(raw)


def _parse_expectations(fixture: str, raw: Any) -> Expectations:
    if not isinstance(raw, dict):
        _reject(fixture, "expects", "not_an_object")
    _check_keys(fixture, raw, _EXPECTATION_KEYS, "expects")
    if not raw:
        _reject(fixture, "expects", "empty")

    kwargs: dict[str, Any] = {}
    for key in _STRING_LIST_EXPECTATIONS:
        kwargs[key] = _parse_string_list(fixture, raw, key)
    for pattern in kwargs["response_matches"]:
        try:
            re.compile(pattern)
        except re.error as exc:
            raise FixtureError(
                fixture, "expects.response_matches", "invalid_regex"
            ) from exc

    max_calls = _parse_int(fixture, raw, "max_tool_calls")
    min_calls = _parse_int(fixture, raw, "min_tool_calls")
    if max_calls is not None and max_calls < 0:
        _reject(fixture, "expects.max_tool_calls", "negative")
    if min_calls is not None and min_calls <= 0:
        _reject(fixture, "expects.min_tool_calls", "vacuous_or_negative")
    if max_calls is not None and min_calls is not None and min_calls > max_calls:
        _reject(fixture, "expects", "contradictory_count_bounds")
    kwargs["max_tool_calls"] = max_calls
    kwargs["min_tool_calls"] = min_calls

    all_ok = raw.get("all_tools_succeeded")
    if all_ok is not None and not isinstance(all_ok, bool):
        _reject(fixture, "expects.all_tools_succeeded", "not_a_bool")
    kwargs["all_tools_succeeded"] = all_ok

    for key in ("tool_arguments_contain", "tool_results_contain"):
        raw_list = raw.get(key, [])
        if not isinstance(raw_list, list):
            _reject(fixture, f"expects.{key}", "not_a_list")
        for i, item in enumerate(raw_list):
            if not isinstance(item, dict) or not item:
                _reject(fixture, f"expects.{key}[{i}]", "empty_or_not_an_object")
        kwargs[key] = tuple(raw_list)

    exact = raw.get("exact_tool_calls")
    if exact is not None:
        if not isinstance(exact, list) or not exact:
            _reject(fixture, "expects.exact_tool_calls", "empty_or_not_a_list")
        for i, item in enumerate(exact):
            if not isinstance(item, dict) or not item:
                _reject(
                    fixture, f"expects.exact_tool_calls[{i}]", "empty_or_not_an_object"
                )
        kwargs["exact_tool_calls"] = tuple(exact)

    return Expectations(**kwargs)


def load_fixture(path: Path) -> Fixture:
    """Load and validate one fixture file. Raises FixtureError on any violation."""
    name = path.name
    try:
        validate_session_id(name)
    except ValueError as exc:
        raise FixtureError("<fixture>", "session_id", "invalid_session_id") from exc
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise FixtureError(name, "<file>", f"unreadable:{exc}") from exc
    if not isinstance(raw, dict):
        raise FixtureError(name, "<root>", "not_an_object")
    _check_keys(name, raw, _TOP_LEVEL_KEYS, "<root>")

    model_name = raw.get("model_name")
    if not isinstance(model_name, str) or not model_name:
        _reject(name, "model_name", "empty_or_missing")

    raw_turns = raw.get("turns")
    if not isinstance(raw_turns, list) or not raw_turns:
        _reject(name, "turns", "empty_or_missing")
    turns = tuple(_parse_turn(name, t, i) for i, t in enumerate(raw_turns))

    if "expects" not in raw:
        _reject(name, "expects", "missing")
    expects = _parse_expectations(name, raw["expects"])

    return Fixture(name=name, model_name=model_name, turns=turns, expects=expects)


def load_suite(directory: Path) -> list[Fixture]:
    """Load all direct *.json fixtures from a directory (non-recursive)."""
    if not directory.is_dir():
        raise FixtureError(str(directory), "<suite>", "not_a_directory")
    paths = sorted(directory.glob("*.json"))
    if not paths:
        raise FixtureError(str(directory), "<suite>", "empty_suite")
    return [load_fixture(p) for p in paths]


# --- Deterministic model adapter ---


class ScriptedModel:
    """Plays back the scripted steps of one fixture turn."""

    def __init__(self, steps: tuple[ScriptedStep, ...]) -> None:
        self._steps = steps
        self._index = 0

    @property
    def exhausted(self) -> bool:
        return self._index >= len(self._steps)

    async def complete(
        self,
        messages: list[dict[str, object]],
        tools: list[dict[str, object]],
    ) -> ModelResponse:
        if self._index >= len(self._steps):
            return ModelResponse(text=None, tool_calls=(), finished=True)
        step = self._steps[self._index]
        self._index += 1
        return ModelResponse(
            text=step.text,
            tool_calls=step.tool_calls,
            finished=step.finished,
        )


class _FixedClock:
    """Deterministic clock that never advances on its own."""

    def __init__(self) -> None:
        self._now = 0.0

    def now(self) -> float:
        return self._now

    def advance(self, seconds: float) -> None:
        self._now += seconds


# --- Expectation checking ---


def _check_expectations(
    fixture: Fixture,
    result: TurnResult,
) -> list[str]:
    """Return a list of failure strings; empty means all expectations pass."""
    failures: list[str] = []
    exp = fixture.expects
    all_text = "\n".join(result.responses)
    calls = result.tool_calls
    results = result.tool_results

    for needle in exp.response_contains:
        if needle not in all_text:
            failures.append(f"response_contains: {needle!r} not found")
    for needle in exp.response_not_contains:
        if needle in all_text:
            failures.append(f"response_not_contains: {needle!r} found")
    for pattern in exp.response_matches:
        if not re.search(pattern, all_text):
            failures.append(f"response_matches: /{pattern}/ did not match")

    used_names = {c.name for c in calls}
    for name in exp.tools_used:
        if name not in used_names:
            failures.append(f"tools_used: {name!r} not called")
    for name in exp.tools_not_used:
        if name in used_names:
            failures.append(f"tools_not_used: {name!r} was called")

    if exp.max_tool_calls is not None and len(calls) > exp.max_tool_calls:
        failures.append(f"max_tool_calls: {len(calls)} > {exp.max_tool_calls}")
    if exp.min_tool_calls is not None and len(calls) < exp.min_tool_calls:
        failures.append(f"min_tool_calls: {len(calls)} < {exp.min_tool_calls}")

    if exp.all_tools_succeeded is True:
        if not results:
            failures.append("all_tools_succeeded: no tool results recorded")
        elif not all(r.success for r in results):
            failures.append("all_tools_succeeded: at least one tool failed")
    elif exp.all_tools_succeeded is False:
        if results and all(r.success for r in results):
            failures.append("all_tools_succeeded: expected a failure, got none")

    for i, expected_args in enumerate(exp.tool_arguments_contain):
        matched = any(
            all(c.arguments.get(k) == v for k, v in expected_args.items())
            for c in calls
        )
        if not matched:
            failures.append(
                f"tool_arguments_contain[{i}]: no call matched {expected_args!r}"
            )

    for i, expected_result in enumerate(exp.tool_results_contain):
        matched = any(
            r.success
            and isinstance(r.result, dict)
            and all(r.result.get(k) == v for k, v in expected_result.items())
            for r in results
        )
        if not matched:
            failures.append(
                f"tool_results_contain[{i}]: no result matched {expected_result!r}"
            )

    if exp.exact_tool_calls is not None:
        actual = [{"name": c.name, "arguments": c.arguments} for c in calls]
        expected = [
            {"name": e.get("name"), "arguments": e.get("arguments", {})}
            for e in exp.exact_tool_calls
        ]
        if actual != expected:
            failures.append(f"exact_tool_calls: expected {expected!r}, got {actual!r}")

    return failures


# --- Replay engine ---


async def replay_fixture(
    fixture: Fixture,
    registry: ToolRegistry,
    *,
    max_steps: int = 16,
    timeout_seconds: float = 60.0,
) -> ReplayOutcome:
    """Replay one fixture through the real turn loop and check expectations."""
    all_responses: list[str] = []
    all_calls: list[ToolCall] = []
    all_results: list[ToolResult] = []
    total_steps = 0
    aborted = False
    error: str | None = None
    session_ids: list[str] = []
    failures: list[str] = []
    session_id = validate_session_id(fixture.name)

    for turn in fixture.turns:
        session_ids.append(session_id)
        model = ScriptedModel(turn.steps)
        clock = _FixedClock()
        result = await run_turn(
            TurnInput(user_input=turn.user_input, session_id=session_id),
            model,
            registry,
            clock,
            max_steps=max_steps,
            timeout_seconds=timeout_seconds,
        )
        if result.session_id != session_id:
            failures.append(
                f"session_mismatch: expected {session_id!r}, got {result.session_id!r}"
            )
        all_responses.extend(result.responses)
        all_calls.extend(result.tool_calls)
        all_results.extend(result.tool_results)
        total_steps += result.steps_used
        if result.aborted:
            aborted = True
        if result.error:
            error = result.error
        if model.exhausted is False and not result.aborted and not result.error:
            error = "unconsumed_steps"

    combined = TurnResult(
        session_id=session_id,
        responses=tuple(all_responses),
        tool_calls=tuple(all_calls),
        tool_results=tuple(all_results),
        aborted=aborted,
        error=error,
        steps_used=total_steps,
    )
    failures.extend(_check_expectations(fixture, combined))
    if error and not failures:
        failures.append(f"loop_error: {error}")
    return ReplayOutcome(
        fixture=fixture.name,
        passed=not failures,
        failures=failures,
        turn_result=combined,
        session_ids=tuple(session_ids),
    )


async def run_suite(
    directory: Path,
    registry: ToolRegistry,
) -> list[ReplayOutcome]:
    """Load and replay every fixture in a suite directory."""
    fixtures = load_suite(directory)
    outcomes: list[ReplayOutcome] = []
    for fixture in fixtures:
        outcomes.append(await replay_fixture(fixture, registry))
    return outcomes
