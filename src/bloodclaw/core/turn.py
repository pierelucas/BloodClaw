"""Asynchronous agent turn with injectable model, clock, and tool registry.

The turn loop enforces a step limit and a wall-clock timeout. The model,
the clock, and the tool registry are injected so the loop is fully
deterministic under test. Tool dispatch goes through the registry; a tool
that is not registered is reported back to the model as an error and never
executed.
"""

from __future__ import annotations

import asyncio
import threading
import time
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class ToolCall:
    """A single tool invocation requested by the model."""

    call_id: str
    name: str
    arguments: dict[str, object]


@dataclass(frozen=True)
class ToolResult:
    """The outcome of a dispatched tool call."""

    call_id: str
    name: str
    success: bool
    result: object = None
    error: str | None = None


@dataclass(frozen=True)
class ModelResponse:
    """One step of the model: optional text, optional tool calls."""

    text: str | None = None
    tool_calls: tuple[ToolCall, ...] = ()
    finished: bool = False


@dataclass(frozen=True)
class TurnInput:
    """Typed input for a single agent turn."""

    user_input: str
    session_id: str
    message_id: str | None = None
    queue_id: str | None = None


@dataclass(frozen=True)
class TurnEvent:
    """One user, assistant, or tool event in actual model order."""

    role: str
    content: str | None = None
    call: ToolCall | None = None
    result: ToolResult | None = None


def validate_session_id(session_id: str) -> str:
    """Return a trimmed session ID or reject it fail-closed."""
    if not isinstance(session_id, str):
        raise ValueError("invalid_session_id")
    if any(ord(character) < 0x20 for character in session_id):
        raise ValueError("invalid_session_id")
    normalized = session_id.strip()
    if not normalized or len(normalized) > 128:
        raise ValueError("invalid_session_id")
    return normalized


@dataclass(frozen=True)
class TurnResult:
    """Everything the loop recorded during one turn."""

    session_id: str
    responses: tuple[str, ...] = ()
    tool_calls: tuple[ToolCall, ...] = ()
    tool_results: tuple[ToolResult, ...] = ()
    aborted: bool = False
    error: str | None = None
    steps_used: int = 0
    events: tuple[TurnEvent, ...] = ()


@runtime_checkable
class ModelAdapter(Protocol):
    """Injectable model interface."""

    async def complete(
        self,
        messages: list[dict[str, object]],
        tools: list[dict[str, object]],
    ) -> ModelResponse: ...


@runtime_checkable
class ToolHandler(Protocol):
    """Injectable tool handler interface."""

    async def call(self, arguments: dict[str, object]) -> object: ...


@runtime_checkable
class ToolRegistry(Protocol):
    """Injectable tool registry. Only registered tools may execute."""

    def get(self, name: str) -> ToolHandler | None: ...

    def definitions(self) -> list[dict[str, object]]: ...


@runtime_checkable
class Clock(Protocol):
    """Injectable clock for deterministic tests."""

    def now(self) -> float: ...


class SystemClock:
    """Wall-clock implementation of the Clock protocol."""

    def now(self) -> float:
        return time.monotonic()


@runtime_checkable
class PauseHook(Protocol):
    """Receive a committed pause epoch after the database transaction."""

    def on_pause(self, epoch: int) -> None: ...


class TurnControlRegistry:
    """Track active turn abort events without owning the turn loop."""

    def __init__(self) -> None:
        self._registrations: dict[
            str, tuple[asyncio.AbstractEventLoop, asyncio.Event]
        ] = {}
        self._lock = threading.Lock()

    def register(self, turn_id: str, abort_event: asyncio.Event) -> None:
        """Register one active turn on its currently running event loop."""
        if (
            not isinstance(turn_id, str)
            or not turn_id
            or len(turn_id) > 128
            or not isinstance(abort_event, asyncio.Event)
        ):
            raise ValueError("invalid_turn_registration")
        loop = asyncio.get_running_loop()
        with self._lock:
            if turn_id in self._registrations:
                raise ValueError("duplicate_turn")
            self._registrations[turn_id] = (loop, abort_event)

    def unregister(self, turn_id: str) -> None:
        """Remove a turn registration; repeated cleanup is harmless."""
        with self._lock:
            self._registrations.pop(turn_id, None)

    def abort_all(self) -> int:
        """Schedule all live registrations and return the delivery count.

        Closed-loop registrations are pruned explicitly. Other delivery errors
        are raised only after every remaining registration was attempted.
        """
        with self._lock:
            registrations = list(self._registrations.items())
        scheduled = 0
        errors: list[RuntimeError] = []
        for turn_id, (loop, abort_event) in registrations:
            try:
                loop.call_soon_threadsafe(abort_event.set)
            except RuntimeError as exc:
                if loop.is_closed():
                    with self._lock:
                        if self._registrations.get(turn_id) == (loop, abort_event):
                            self._registrations.pop(turn_id, None)
                    continue
                errors.append(exc)
            else:
                scheduled += 1
        if errors:
            raise errors[0]
        return scheduled

    def on_pause(self, epoch: int) -> None:
        """Implement PauseHook; resume never clears these events."""
        if type(epoch) is not int or epoch < 0:
            raise ValueError("invalid_pause_epoch")
        self.abort_all()


class TurnAbortedError(Exception):
    """Raised internally when the turn is aborted."""


class DeadlineExceededError(TurnAbortedError):
    """Raised internally when the turn deadline has elapsed."""


@dataclass
class _TurnState:
    messages: list[dict[str, object]] = field(default_factory=list)
    responses: list[str] = field(default_factory=list)
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_results: list[ToolResult] = field(default_factory=list)
    steps_used: int = 0
    events: list[TurnEvent] = field(default_factory=list)


async def _dispatch(
    call: ToolCall,
    registry: ToolRegistry,
) -> ToolResult:
    """Dispatch one tool call through the registry. Unknown tools fail closed."""
    handler = registry.get(call.name)
    if handler is None:
        return ToolResult(
            call_id=call.call_id,
            name=call.name,
            success=False,
            error="tool_not_available",
        )
    try:
        value = await handler.call(call.arguments)
    except Exception as exc:  # noqa: BLE001
        return ToolResult(
            call_id=call.call_id,
            name=call.name,
            success=False,
            error=f"tool_error:{type(exc).__name__}",
        )
    return ToolResult(
        call_id=call.call_id,
        name=call.name,
        success=True,
        result=value,
    )


async def run_turn(
    turn_input: TurnInput,
    model: ModelAdapter,
    registry: ToolRegistry,
    clock: Clock,
    *,
    max_steps: int = 8,
    timeout_seconds: float = 30.0,
    abort_event: asyncio.Event | None = None,
) -> TurnResult:
    """Run one agent turn through the model/tool loop.

    Enforces ``max_steps`` and ``timeout_seconds``. When ``abort_event`` is
    set, the loop stops at the next checkpoint and reports ``aborted=True``.
    Tools not present in the registry are never executed; the model receives
    an error result instead.
    """
    session_id = validate_session_id(turn_input.session_id)
    state = _TurnState()
    state.messages.append({"role": "user", "content": turn_input.user_input})
    state.events.append(TurnEvent(role="user", content=turn_input.user_input))
    deadline = clock.now() + timeout_seconds
    tool_definitions = registry.definitions()

    def _check_abort() -> None:
        if abort_event is not None and abort_event.is_set():
            raise TurnAbortedError

    def _check_deadline() -> None:
        if clock.now() > deadline:
            raise DeadlineExceededError

    try:
        while state.steps_used < max_steps:
            _check_abort()
            _check_deadline()
            state.steps_used += 1

            response = await model.complete(state.messages, tool_definitions)
            _check_abort()

            if response.text:
                state.responses.append(response.text)
                state.events.append(TurnEvent(role="assistant", content=response.text))
                state.messages.append({"role": "assistant", "content": response.text})

            if response.finished or not response.tool_calls:
                break

            for call in response.tool_calls:
                _check_abort()
                _check_deadline()
                state.tool_calls.append(call)
                state.events.append(TurnEvent(role="assistant", call=call))
                result = await _dispatch(call, registry)
                state.tool_results.append(result)
                state.events.append(TurnEvent(role="tool", result=result))
                state.messages.append(
                    {
                        "role": "tool",
                        "call_id": call.call_id,
                        "name": call.name,
                        "success": result.success,
                        "result": result.result if result.success else None,
                        "error": result.error,
                    }
                )
        else:
            _check_abort()
            _check_deadline()
            return TurnResult(
                session_id=session_id,
                responses=tuple(state.responses),
                tool_calls=tuple(state.tool_calls),
                tool_results=tuple(state.tool_results),
                events=tuple(state.events),
                error="max_steps_exceeded",
                steps_used=state.steps_used,
            )

        _check_abort()
        _check_deadline()
    except DeadlineExceededError:
        return TurnResult(
            session_id=session_id,
            responses=tuple(state.responses),
            tool_calls=tuple(state.tool_calls),
            tool_results=tuple(state.tool_results),
            events=tuple(state.events),
            aborted=True,
            error="deadline_exceeded",
            steps_used=state.steps_used,
        )
    except TurnAbortedError:
        return TurnResult(
            session_id=session_id,
            responses=tuple(state.responses),
            tool_calls=tuple(state.tool_calls),
            tool_results=tuple(state.tool_results),
            events=tuple(state.events),
            aborted=True,
            steps_used=state.steps_used,
        )

    return TurnResult(
        session_id=session_id,
        responses=tuple(state.responses),
        tool_calls=tuple(state.tool_calls),
        tool_results=tuple(state.tool_results),
        events=tuple(state.events),
        steps_used=state.steps_used,
    )
