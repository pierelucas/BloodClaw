"""Principal-scoped queue scheduling and transactional gateway turn running."""

from __future__ import annotations

import asyncio
import hashlib
import json
import sys
import time
from collections.abc import Callable

from bloodclaw.core.turn import (
    Clock,
    ModelAdapter,
    ToolCall,
    ToolRegistry,
    TurnControlRegistry,
    TurnInput,
    TurnResult,
    run_turn,
)
from bloodclaw.storage.worker import (
    IdentityError,
    IncomingMessage,
    PrincipalRef,
    QueueItem,
    SessionRecord,
    Storage,
    StorageError,
)

__all__ = [
    "GatewayTurnRunner",
    "QueueFullError",
    "QueueItem",
    "SessionScheduler",
]


class QueueFullError(RuntimeError):
    """Stable visible queue_full rejection without eviction."""


def _wall_timestamp() -> int:
    return int(time.time())


class SessionScheduler:
    """Schedule one principal's control-first, round-robin queue work."""

    def __init__(
        self,
        storage: Storage,
        *,
        max_depth_per_session: int = 32,
        principal: PrincipalRef | None = None,
        boot_id: str | None = None,
        rotation: str | None = None,
        time_factory: Callable[[], int] | None = None,
    ) -> None:
        if type(max_depth_per_session) is not int or not (
            1 <= max_depth_per_session <= 1024
        ):
            raise StorageError("invalid_limit")
        self._storage = storage
        self._max_depth = max_depth_per_session
        self._principal = principal
        self._boot_id = boot_id
        self._rotation = rotation
        self._time_factory = time_factory or _wall_timestamp

    def _bind_principal(self, principal: PrincipalRef) -> PrincipalRef:
        if (
            self._principal is not None
            and self._principal.principal_id != principal.principal_id
        ):
            raise IdentityError("scope_denied")
        current = self._storage.require_principal(principal.principal_id)
        self._principal = current
        return current

    def _bound_principal(self) -> PrincipalRef:
        if self._principal is None:
            raise IdentityError("scope_denied")
        current = self._storage.require_principal(self._principal.principal_id)
        self._principal = current
        return current

    def submit(
        self,
        session_id: str,
        message: IncomingMessage,
        lane: str,
        principal: PrincipalRef,
        enqueued_at: int,
    ) -> QueueItem | None:
        """Submit through one storage transaction; None means duplicate."""
        current = self._bind_principal(principal)
        try:
            return self._storage.submit_queue_item(
                session_id,
                message,
                lane,
                current,
                enqueued_at,
                self._max_depth,
            )
        except StorageError as exc:
            if str(exc) == "queue_full":
                raise QueueFullError("queue_full") from None
            raise

    def next_action(self, active_session_ids: set[str]) -> QueueItem | None:
        """Claim the next control or rotating normal item with a valid boot."""
        current = self._bound_principal()
        if self._boot_id is None:
            raise StorageError("recovery_required")
        item = self._storage.claim_next_queue_item(
            active_session_ids,
            current,
            self._boot_id,
            self._time_factory(),
            self._rotation,
        )
        if item is not None and item.lane == "normal":
            self._rotation = item.session_id
        return item

    def complete(
        self, queue_id: str, state: str, error_code: str | None = None
    ) -> None:
        """Complete control or otherwise turn-free work with a terminal CAS."""
        current = self._bound_principal()
        if self._boot_id is None:
            raise StorageError("recovery_required")
        self._storage.set_queue_item_state(
            queue_id,
            state,
            current,
            boot_id=self._boot_id,
            error_code=error_code,
            finished_at=self._time_factory(),
        )

    def pending_count(self, session_id: str) -> int:
        """Return the authorized session's queued plus running depth."""
        return self._storage.pending_count(session_id, self._bound_principal())


class GatewayTurnRunner:
    """Own begin_turn, run_turn, and atomic record_turn queue completion."""

    def __init__(
        self,
        storage: Storage,
        controls: TurnControlRegistry,
        *,
        time_factory: Callable[[], int] | None = None,
    ) -> None:
        self._storage = storage
        self._controls = controls
        self._time_factory = time_factory or _wall_timestamp

    @staticmethod
    def _message_id(turn_id: str, index: int) -> str:
        digest = hashlib.sha256(f"{turn_id}\0{index}".encode()).hexdigest()
        return f"msg-{digest}"

    @classmethod
    def _messages(
        cls,
        turn_id: str,
        session: SessionRecord,
        user_input: str,
        turn_result: TurnResult,
    ) -> tuple[IncomingMessage, ...]:
        if not turn_result.events:
            raise StorageError("invalid_message")
        calls: dict[str, ToolCall] = {}
        for event in turn_result.events:
            if event.call is not None:
                calls[event.call.call_id] = event.call
        messages: list[IncomingMessage] = []
        for index, event in enumerate(turn_result.events):
            if index == 0:
                if event.role != "user" or event.content != user_input:
                    raise StorageError("invalid_message")
                continue
            content: str
            sender: str
            role: str
            if event.role == "assistant" and event.call is not None:
                sender = "assistant"
                role = "assistant"
                content = json.dumps(
                    {
                        "call_id": event.call.call_id,
                        "name": event.call.name,
                        "arguments": event.call.arguments,
                    },
                    sort_keys=True,
                    allow_nan=False,
                )
            elif event.role == "assistant" and event.content is not None:
                sender = "assistant"
                role = "assistant"
                content = event.content
            elif event.role == "tool" and event.result is not None:
                tool_result = event.result
                call = calls.get(tool_result.call_id)
                if call is None:
                    raise StorageError("invalid_message")
                sender = call.name
                role = "tool"
                content = json.dumps(
                    {
                        "call_id": tool_result.call_id,
                        "success": tool_result.success,
                        "result": tool_result.result,
                        "error": tool_result.error,
                    },
                    sort_keys=True,
                    allow_nan=False,
                )
            else:
                raise StorageError("invalid_message")
            messages.append(
                IncomingMessage(
                    cls._message_id(turn_id, index),
                    session.key,
                    sender,
                    content,
                    role=role,
                    provenance="agent",
                    turn_id=turn_id,
                )
            )
        return tuple(messages)

    def _record_exception(
        self,
        turn_id: str,
        session_id: str,
        queue_id: str,
        principal: PrincipalRef,
        error_code: str,
        primary: BaseException,
    ) -> None:
        try:
            self._storage.record_turn(
                turn_id,
                session_id,
                (),
                principal,
                state="failed",
                ended_at=self._time_factory(),
                error_code=error_code,
                queue_id=queue_id,
            )
        except BaseException as cleanup:
            primary.add_note(f"turn_cleanup:{type(cleanup).__name__}")

    async def run(
        self,
        turn_input: TurnInput,
        principal: PrincipalRef,
        boot_id: str,
        model: ModelAdapter,
        registry: ToolRegistry,
        clock: Clock,
    ) -> TurnResult:
        """Run one claimed normal item without holding a DB lock across awaits."""
        message_id = turn_input.message_id
        queue_id = turn_input.queue_id
        if message_id is None:
            raise StorageError("invalid_message")
        if queue_id is None:
            raise StorageError("invalid_queue")
        session = self._storage.get_session(turn_input.session_id, principal)
        turn_id = self._storage.begin_turn(
            turn_input.session_id,
            principal,
            boot_id,
            self._time_factory(),
            message_id=message_id,
            expected_content=turn_input.user_input,
            queue_id=queue_id,
        )
        registered = False
        try:
            try:
                abort_event = asyncio.Event()
                self._controls.register(turn_id, abort_event)
                registered = True
            except BaseException as primary:
                self._record_exception(
                    turn_id,
                    turn_input.session_id,
                    queue_id,
                    principal,
                    "turn_state_conflict",
                    primary,
                )
                raise
            try:
                result = await run_turn(
                    turn_input,
                    model,
                    registry,
                    clock,
                    abort_event=abort_event,
                )
                messages = self._messages(
                    turn_id,
                    session,
                    turn_input.user_input,
                    result,
                )
                ended_at = self._time_factory()
            except BaseException as primary:
                self._record_exception(
                    turn_id,
                    turn_input.session_id,
                    queue_id,
                    principal,
                    f"turn:{type(primary).__name__}",
                    primary,
                )
                raise
            if result.aborted:
                state = "aborted"
            elif result.error is not None:
                state = "failed"
            else:
                state = "completed"
            self._storage.record_turn(
                turn_id,
                turn_input.session_id,
                messages,
                principal,
                state=state,
                ended_at=ended_at,
                error_code=result.error,
                queue_id=queue_id,
            )
            return result
        finally:
            active = sys.exc_info()[1]
            if registered:
                try:
                    self._controls.unregister(turn_id)
                except BaseException as cleanup:
                    if active is None:
                        raise
                    active.add_note(f"turn_unregister:{type(cleanup).__name__}")
