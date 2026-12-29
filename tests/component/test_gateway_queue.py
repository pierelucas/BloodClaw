"""Real-SQLite component evidence for queue scheduling and turn running."""

from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path

from bloodclaw.config.loader import (
    GatewayConfig,
    GatewaySettings,
    QueueConfig,
    StorageConfig,
    load_config,
    save_config,
)
from bloodclaw.core.turn import (
    ModelResponse,
    ToolCall,
    TurnControlRegistry,
    TurnInput,
    TurnResult,
)
from bloodclaw.gateway.identity import PrincipalRegistry
from bloodclaw.gateway.queue import (
    GatewayTurnRunner,
    QueueFullError,
    QueueItem,
    SessionScheduler,
)
from bloodclaw.storage.worker import (
    IdentityError,
    IncomingMessage,
    PrincipalRef,
    SessionKey,
    SessionRecord,
    Storage,
    StorageError,
)


class _FixedClock:
    def now(self) -> float:
        return 0.0


class _EchoHandler:
    name = "echo"

    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def definition(self) -> dict[str, object]:
        return {"name": self.name, "description": "Synthetic test echo"}

    async def call(self, arguments: dict[str, object]) -> object:
        self.calls.append(arguments)
        return {"echo": arguments.get("value")}


class _Registry:
    def __init__(self) -> None:
        self.handler = _EchoHandler()

    def get(self, name: str) -> _EchoHandler | None:
        return self.handler if name == self.handler.name else None

    def definitions(self) -> list[dict[str, object]]:
        return [self.handler.definition()]


class _ScriptedModel:
    def __init__(
        self,
        responses: tuple[ModelResponse | Exception, ...],
        callback: Callable[[int], None] | None = None,
    ) -> None:
        self._responses = responses
        self._callback = callback
        self._index = 0
        self.calls: list[list[dict[str, object]]] = []

    async def complete(
        self,
        messages: list[dict[str, object]],
        tools: list[dict[str, object]],
    ) -> ModelResponse:
        self.calls.append(list(messages))
        if self._callback is not None:
            self._callback(len(self.calls))
        if self._index >= len(self._responses):
            return ModelResponse(finished=True)
        response = self._responses[self._index]
        self._index += 1
        if isinstance(response, Exception):
            raise response
        return response


class QueueTestCase(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._old_umask = os.umask(0o077)
        self.addCleanup(os.umask, self._old_umask)
        self.root = Path(self._tmp.name)
        self.db_path = self.root / "queue.sqlite"
        self._timestamp = 0
        self._fail_queue = False
        counts: dict[str, int] = {}

        def id_factory(prefix: str) -> str:
            counts[prefix] = counts.get(prefix, 0) + 1
            if prefix == "queue" and self._fail_queue:
                self._fail_queue = False
                raise ValueError("injected queue ID failure")
            return f"{prefix}-{counts[prefix]}"

        self.storage = Storage(self.db_path, id_factory=id_factory)
        self.storage.open()
        self.addCleanup(self.storage.close)
        self.principal = PrincipalRegistry(self.storage).initialize_local_owner(
            uid=1000, created_at=1
        )
        self.storage.register_boot("boot-test", 123, 1)
        self.controls = TurnControlRegistry()
        self.scheduler = self._scheduler()

    def _tick(self) -> int:
        self._timestamp += 1
        return self._timestamp

    def _scheduler(
        self,
        *,
        storage: Storage | None = None,
        principal: PrincipalRef | None = None,
        max_depth: int = 32,
        boot_id: str | None = "boot-test",
        rotation: str | None = None,
    ) -> SessionScheduler:
        return SessionScheduler(
            storage or self.storage,
            max_depth_per_session=max_depth,
            principal=principal or self.principal,
            boot_id=boot_id,
            rotation=rotation,
            time_factory=self._tick,
        )

    def _runner(self, controls: TurnControlRegistry | None = None) -> GatewayTurnRunner:
        return GatewayTurnRunner(
            self.storage,
            controls or self.controls,
            time_factory=self._tick,
        )

    def _session(
        self, conversation: str, principal: PrincipalRef | None = None
    ) -> SessionRecord:
        return self.storage.ensure_session(
            SessionKey("synthetic", "cli", conversation, ""),
            principal or self.principal,
            created_at=1,
        )

    @staticmethod
    def _message(
        session: SessionRecord, message_id: str, content: str | None = None
    ) -> IncomingMessage:
        return IncomingMessage(
            message_id,
            session.key,
            "user",
            content or message_id,
            provenance="untrusted",
        )

    def _rows(
        self, sql: str, parameters: tuple[object, ...] = ()
    ) -> list[tuple[object, ...]]:
        conn = sqlite3.connect(str(self.db_path))
        try:
            return conn.execute(sql, parameters).fetchall()
        finally:
            conn.close()

    def _execute(self, sql: str, parameters: tuple[object, ...] = ()) -> None:
        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.execute(sql, parameters)
            conn.commit()
        finally:
            conn.close()

    async def _run(
        self,
        item: QueueItem,
        model: _ScriptedModel,
        *,
        registry: _Registry | None = None,
        runner: GatewayTurnRunner | None = None,
    ) -> TurnResult:
        message = self.storage.get_message(item.message_id, self.principal)
        self.assertIsNotNone(message)
        assert message is not None
        turn_input = TurnInput(
            user_input=message.content,
            session_id=item.session_id,
            message_id=item.message_id,
            queue_id=item.queue_id,
        )
        return await (runner or self._runner()).run(
            turn_input,
            self.principal,
            "boot-test",
            model,
            registry or _Registry(),
            _FixedClock(),
        )


class SessionSchedulerTests(QueueTestCase):
    def test_fifo_order_per_session(self) -> None:
        session = self._session("fifo")
        for index in range(3):
            self.scheduler.submit(
                session.session_id,
                self._message(session, f"m{index}"),
                "normal",
                self.principal,
                index,
            )
        first = self.storage.next_queue_item(
            session.session_id, "normal", self.principal
        )
        self.assertIsNotNone(first)
        self.assertEqual(first.message_id, "m0")

        claimed: list[str] = []
        for _ in range(3):
            item = self.scheduler.next_action(set())
            self.assertIsNotNone(item)
            claimed.append(item.message_id)
            self.scheduler.complete(item.queue_id, "done")
        self.assertEqual(claimed, ["m0", "m1", "m2"])
        self.assertIsNone(self.scheduler.next_action(set()))

    def test_queue_full_visible_rejection(self) -> None:
        scheduler = self._scheduler(max_depth=2)
        session = self._session("bounded")
        first = self._message(session, "m1")
        scheduler.submit(
            session.session_id, first, "normal", self.principal, 1
        )
        scheduler.submit(
            session.session_id,
            self._message(session, "m2"),
            "normal",
            self.principal,
            2,
        )
        self.assertIsNone(
            scheduler.submit(
                session.session_id, first, "normal", self.principal, 3
            )
        )
        before = self.storage.stats(self.principal)
        with self.assertRaisesRegex(QueueFullError, "queue_full"):
            scheduler.submit(
                session.session_id,
                self._message(session, "m3"),
                "normal",
                self.principal,
                4,
            )
        self.assertEqual(self.storage.stats(self.principal), before)

        item = scheduler.next_action(set())
        self.assertIsNotNone(item)
        scheduler.complete(item.queue_id, "done")
        accepted = scheduler.submit(
            session.session_id,
            self._message(session, "m3"),
            "normal",
            self.principal,
            5,
        )
        self.assertIsNotNone(accepted)
        self.assertEqual(self.storage.stats(self.principal)["next_message_seq"], 4)

    def test_round_robin_fairness(self) -> None:
        first = self._session("fair-a")
        second = self._session("fair-b")
        enqueued_at = 0
        for session, prefix in ((first, "a"), (second, "b")):
            for index in range(3):
                enqueued_at += 1
                self.scheduler.submit(
                    session.session_id,
                    self._message(session, f"{prefix}{index}"),
                    "normal",
                    self.principal,
                    enqueued_at,
                )

        claimed: list[tuple[str, str]] = []
        for _ in range(6):
            item = self.scheduler.next_action(set())
            self.assertIsNotNone(item)
            claimed.append((item.session_id, item.message_id))
            self.scheduler.complete(item.queue_id, "done")
        self.assertEqual(
            [session_id for session_id, _ in claimed],
            [
                first.session_id,
                second.session_id,
                first.session_id,
                second.session_id,
                first.session_id,
                second.session_id,
            ],
        )
        self.assertEqual(
            [message_id for _, message_id in claimed],
            ["a0", "b0", "a1", "b1", "a2", "b2"],
        )

    def test_two_sessions_full_queue_duplicate_process_evidence(self) -> None:
        scheduler = self._scheduler(max_depth=1)
        first = self._session("boundary-a")
        second = self._session("boundary-b")
        first_message = self._message(first, "a1")
        scheduler.submit(
            first.session_id, first_message, "normal", self.principal, 1
        )
        scheduler.submit(
            second.session_id,
            self._message(second, "b1"),
            "normal",
            self.principal,
            2,
        )
        self.assertIsNone(
            scheduler.submit(
                first.session_id, first_message, "normal", self.principal, 3
            )
        )
        before = self.storage.stats(self.principal)
        with self.assertRaises(QueueFullError):
            scheduler.submit(
                second.session_id,
                self._message(second, "b2"),
                "normal",
                self.principal,
                4,
            )
        self.assertEqual(self.storage.stats(self.principal), before)

        evidence: list[tuple[str, str, str]] = []
        for expected_session, expected_message in (
            (first.session_id, "a1"),
            (second.session_id, "b1"),
        ):
            item = scheduler.next_action(set())
            self.assertIsNotNone(item)
            self.assertEqual(item.session_id, expected_session)
            self.assertEqual(item.message_id, expected_message)
            scheduler.complete(item.queue_id, "done")
            evidence.append((item.session_id, item.message_id, "done"))

        for session, message_id, enqueued_at in (
            (first, "a2", 5),
            (second, "b2", 6),
        ):
            accepted = scheduler.submit(
                session.session_id,
                self._message(session, message_id),
                "normal",
                self.principal,
                enqueued_at,
            )
            self.assertIsNotNone(accepted)
        for expected_session, expected_message in (
            (first.session_id, "a2"),
            (second.session_id, "b2"),
        ):
            item = scheduler.next_action(set())
            self.assertIsNotNone(item)
            self.assertEqual(item.session_id, expected_session)
            self.assertEqual(item.message_id, expected_message)
            scheduler.complete(item.queue_id, "done")
            evidence.append((item.session_id, item.message_id, "done"))

        self.assertEqual(
            evidence,
            [
                (first.session_id, "a1", "done"),
                (second.session_id, "b1", "done"),
                (first.session_id, "a2", "done"),
                (second.session_id, "b2", "done"),
            ],
        )
        self.assertIsNone(
            scheduler.submit(
                first.session_id, first_message, "normal", self.principal, 7
            )
        )
        self.assertEqual(
            self._rows(
                "SELECT message_id, COUNT(*) FROM queue_items "
                "GROUP BY message_id ORDER BY message_id"
            ),
            [("a1", 1), ("a2", 1), ("b1", 1), ("b2", 1)],
        )

    def test_control_lane_preempts(self) -> None:
        scheduler = self._scheduler(max_depth=1)
        session = self._session("control")
        scheduler.submit(
            session.session_id,
            self._message(session, "normal-old"),
            "normal",
            self.principal,
            1,
        )
        for index in range(2):
            scheduler.submit(
                session.session_id,
                self._message(session, f"control-{index}"),
                "control",
                self.principal,
                index + 2,
            )
        for expected in ("control-0", "control-1", "normal-old"):
            item = scheduler.next_action(set())
            self.assertIsNotNone(item)
            self.assertEqual(item.message_id, expected)
            scheduler.complete(item.queue_id, "done")

    def test_one_active_turn_per_session(self) -> None:
        session = self._session("active")
        for index in range(2):
            self.scheduler.submit(
                session.session_id,
                self._message(session, f"m{index}"),
                "normal",
                self.principal,
                index,
            )
        first = self.scheduler.next_action(set())
        self.assertIsNotNone(first)
        self.assertIsNone(self.scheduler.next_action(set()))
        self.assertIsNone(self.scheduler.next_action({session.session_id}))
        self.assertEqual(
            self._rows(
                "SELECT COUNT(*) FROM queue_items WHERE state = 'running'"
            ),
            [(1,)],
        )
        self.scheduler.complete(first.queue_id, "done")
        second = self.scheduler.next_action(set())
        self.assertIsNotNone(second)
        self.scheduler.complete(second.queue_id, "done")

    def test_cas_prevents_double_claim(self) -> None:
        session = self._session("cas")
        self.scheduler.submit(
            session.session_id,
            self._message(session, "only"),
            "normal",
            self.principal,
            1,
        )
        other = Storage(self.db_path)
        other.open()
        try:
            other_principal = PrincipalRegistry(other).resolve_local_owner(uid=1000)
            other_scheduler = self._scheduler(
                storage=other, principal=other_principal
            )
            first = self.scheduler.next_action(set())
            second = other_scheduler.next_action(set())
            self.assertIsNotNone(first)
            self.assertIsNone(second)
        finally:
            other.close()

    def test_pause_epoch_invalidates_pending_work(self) -> None:
        session = self._session("pause-pending")
        self.scheduler.submit(
            session.session_id,
            self._message(session, "normal"),
            "normal",
            self.principal,
            1,
        )
        self.scheduler.submit(
            session.session_id,
            self._message(session, "control"),
            "control",
            self.principal,
            2,
        )
        epoch = self.storage.set_paused(True, self.principal, paused_at=50)
        self.assertEqual(epoch, 1)
        self.assertEqual(
            self._rows(
                "SELECT state, finished_at, error_code FROM queue_items "
                "WHERE message_id = 'normal'"
            ),
            [("discarded", 50, "gateway_paused")],
        )
        with self.assertRaisesRegex(StorageError, "gateway_paused"):
            self.scheduler.submit(
                session.session_id,
                self._message(session, "new-normal"),
                "normal",
                self.principal,
                3,
            )
        control = self.scheduler.next_action(set())
        self.assertIsNotNone(control)
        self.assertEqual(control.message_id, "control")
        self.scheduler.complete(control.queue_id, "done")
        self.storage.set_paused(False, self.principal)
        self.assertIsNone(self.scheduler.next_action(set()))
        self.assertIsNone(self._scheduler().next_action(set()))
        self.assertEqual(
            self._rows("SELECT value FROM gateway_state WHERE key = 'pause_epoch'"),
            [("1",)],
        )

    def test_foreign_scope_invisible_and_denied(self) -> None:
        registry = PrincipalRegistry(self.storage)
        other = registry.ensure_owner(
            "uid:2000",
            "cli",
            registry.make_owner_scope("uid:2000", "local"),
            created_at=1,
        )
        other_session = self._session("other-scope", other)
        other_scheduler = self._scheduler(principal=other)
        other_scheduler.submit(
            other_session.session_id,
            self._message(other_session, "other-message"),
            "normal",
            other,
            1,
        )
        with self.assertRaises(IdentityError):
            self.scheduler.submit(
                other_session.session_id,
                self._message(other_session, "foreign-message"),
                "normal",
                self.principal,
                2,
            )
        with self.assertRaises(IdentityError):
            self.storage.pending_count(other_session.session_id, self.principal)
        self.assertIsNone(self.scheduler.next_action(set()))
        self.assertEqual(self.storage.stats(self.principal)["queue_depths"], {})
        self.assertIn(
            other_session.session_id,
            self.storage.stats(other)["queue_depths"],
        )

    def test_empty_queue_and_invalid_dispatch_inputs(self) -> None:
        self.assertIsNone(self.scheduler.next_action(set()))
        with self.assertRaisesRegex(StorageError, "recovery_required"):
            self._scheduler(boot_id="boot-missing").next_action(set())
        with self.assertRaises(IdentityError):
            SessionScheduler(self.storage, boot_id="boot-test").next_action(set())
        with self.assertRaisesRegex(StorageError, "invalid_limit"):
            SessionScheduler(self.storage, max_depth_per_session=True)
        with self.assertRaisesRegex(StorageError, "invalid_session"):
            self.scheduler.next_action([])  # type: ignore[arg-type]

    def test_finished_boot_blocks_claim_and_direct_complete(self) -> None:
        first = self._session("boot-first")
        second = self._session("boot-second")
        self.scheduler.submit(
            first.session_id,
            self._message(first, "running"),
            "normal",
            self.principal,
            1,
        )
        self.scheduler.submit(
            second.session_id,
            self._message(second, "queued"),
            "normal",
            self.principal,
            2,
        )
        running = self.scheduler.next_action(set())
        self.assertIsNotNone(running)
        self.storage.finish_boot("boot-test", 90, clean_shutdown=True)
        with self.assertRaisesRegex(StorageError, "recovery_required"):
            self.scheduler.next_action({first.session_id})
        with self.assertRaisesRegex(StorageError, "recovery_required"):
            self.scheduler.complete(running.queue_id, "done")
        self.assertEqual(
            self._rows(
                "SELECT message_id, state FROM queue_items ORDER BY message_id"
            ),
            [("queued", "queued"), ("running", "running")],
        )

    def test_config_drives_scheduler_depth(self) -> None:
        config_path = self.root / "config.toml"
        save_config(
            config_path,
            GatewayConfig(
                storage=StorageConfig(data_root=self.root / "data"),
                gateway=GatewaySettings(queue=QueueConfig(max_depth=1)),
            ),
        )
        config = load_config(config_path, env={})
        scheduler = self._scheduler(max_depth=config.gateway.queue.max_depth)
        session = self._session("configured")
        scheduler.submit(
            session.session_id,
            self._message(session, "one"),
            "normal",
            self.principal,
            1,
        )
        with self.assertRaises(QueueFullError):
            scheduler.submit(
                session.session_id,
                self._message(session, "two"),
                "normal",
                self.principal,
                2,
            )

    def test_submit_failure_rolls_back_message_and_sequence(self) -> None:
        session = self._session("atomic-submit")
        message = self._message(session, "retry")
        self._fail_queue = True
        with self.assertRaisesRegex(StorageError, "invalid_queue"):
            self.scheduler.submit(
                session.session_id, message, "normal", self.principal, 1
            )
        stats = self.storage.stats(self.principal)
        self.assertEqual(stats["messages"], 0)
        self.assertEqual(stats["next_message_seq"], 1)
        self.assertEqual(stats["queue_depths"], {})

        accepted = self.scheduler.submit(
            session.session_id, message, "normal", self.principal, 2
        )
        self.assertIsNotNone(accepted)
        self.assertIsNone(
            self.scheduler.submit(
                session.session_id, message, "normal", self.principal, 3
            )
        )
        self.assertEqual(
            self._rows("SELECT COUNT(*) FROM queue_items"),
            [(1,)],
        )

    def test_direct_completion_rejects_open_turn(self) -> None:
        session = self._session("direct-complete")
        self.scheduler.submit(
            session.session_id,
            self._message(session, "message"),
            "normal",
            self.principal,
            1,
        )
        item = self.scheduler.next_action(set())
        self.assertIsNotNone(item)
        turn_id = self.storage.begin_turn(
            session.session_id,
            self.principal,
            "boot-test",
            10,
            message_id=item.message_id,
            expected_content="message",
            queue_id=item.queue_id,
        )
        with self.assertRaisesRegex(StorageError, "queue_state_conflict"):
            self.scheduler.complete(item.queue_id, "done")
        self.assertEqual(
            self._rows("SELECT state FROM turns WHERE turn_id = ?", (turn_id,)),
            [("open",)],
        )
        self.storage.record_turn(
            turn_id,
            session.session_id,
            (),
            self.principal,
            state="failed",
            ended_at=11,
            queue_id=item.queue_id,
        )


class GatewayTurnRunnerTests(QueueTestCase):
    async def test_duplicate_message_exactly_one_queue_item(self) -> None:
        session = self._session("duplicate")
        message = self._message(session, "same")
        self.scheduler.submit(
            session.session_id, message, "normal", self.principal, 1
        )
        self.assertIsNone(
            self.scheduler.submit(
                session.session_id, message, "normal", self.principal, 2
            )
        )
        item = self.scheduler.next_action(set())
        self.assertIsNotNone(item)
        model = _ScriptedModel((ModelResponse(text="Done", finished=True),))
        result = await self._run(item, model)
        self.assertEqual(result.responses, ("Done",))
        self.assertIsNone(
            self.scheduler.submit(
                session.session_id, message, "normal", self.principal, 3
            )
        )
        self.assertEqual(
            self._rows("SELECT COUNT(*) FROM turns"),
            [(1,)],
        )
        second_model = _ScriptedModel((ModelResponse(text="Again", finished=True),))
        with self.assertRaises(StorageError):
            await self._run(item, second_model)
        self.assertEqual(second_model.calls, [])
        self.assertEqual(
            self._rows("SELECT COUNT(*) FROM messages"),
            [(2,)],
        )

    async def test_runner_persists_ordered_tool_events(self) -> None:
        session = self._session("events")
        self.scheduler.submit(
            session.session_id,
            self._message(session, "user", "Hello"),
            "normal",
            self.principal,
            1,
        )
        item = self.scheduler.next_action(set())
        self.assertIsNotNone(item)
        call = ToolCall(call_id="call-1", name="echo", arguments={"value": 1})
        model = _ScriptedModel(
            (
                ModelResponse(tool_calls=(call,)),
                ModelResponse(text="Done", finished=True),
            )
        )
        registry = _Registry()
        result = await self._run(item, model, registry=registry)
        self.assertEqual(
            [event.role for event in result.events],
            ["user", "assistant", "tool", "assistant"],
        )
        self.assertEqual(len(registry.handler.calls), 1)
        rows = self._rows("SELECT role, turn_id FROM messages ORDER BY seq")
        self.assertEqual(
            [row[0] for row in rows],
            ["user", "assistant", "tool", "assistant"],
        )
        turn_id = rows[0][1]
        self.assertTrue(all(row[1] == turn_id for row in rows))
        self.assertEqual(
            self._rows(
                "SELECT state, boot_id FROM turns WHERE turn_id = ?", (turn_id,)
            ),
            [("completed", "boot-test")],
        )
        self.assertEqual(
            self._rows(
                "SELECT state, boot_id, finished_at IS NOT NULL FROM queue_items "
                "WHERE queue_id = ?",
                (item.queue_id,),
            ),
            [("done", "boot-test", 1)],
        )
        contents = self._rows(
            "SELECT content FROM messages WHERE role IN ('assistant', 'tool') "
            "ORDER BY seq"
        )
        self.assertEqual(json.loads(contents[0][0])["call_id"], "call-1")
        self.assertEqual(json.loads(contents[1][0])["call_id"], "call-1")
        self.assertEqual(contents[2][0], "Done")

    async def test_queue_conflict_rolls_back_events_and_turn(self) -> None:
        session = self._session("conflict")
        self.scheduler.submit(
            session.session_id,
            self._message(session, "message"),
            "normal",
            self.principal,
            1,
        )
        item = self.scheduler.next_action(set())
        self.assertIsNotNone(item)

        def corrupt_queue(call_count: int) -> None:
            self.assertEqual(call_count, 1)
            self._execute(
                "UPDATE queue_items SET state = 'failed', finished_at = 99, "
                "error_code = 'injected' WHERE queue_id = ?",
                (item.queue_id,),
            )

        model = _ScriptedModel(
            (ModelResponse(text="Not committed", finished=True),),
            callback=corrupt_queue,
        )
        with self.assertRaisesRegex(StorageError, "queue_state_conflict"):
            await self._run(item, model)
        self.assertEqual(
            self._rows("SELECT COUNT(*) FROM messages"),
            [(1,)],
        )
        self.assertEqual(
            self._rows("SELECT state FROM turns"),
            [("open",)],
        )
        self.assertEqual(
            self._rows("SELECT state, error_code FROM queue_items"),
            [("failed", "injected")],
        )

    async def test_pause_aborts_running_turn(self) -> None:
        class BlockingModel:
            def __init__(self) -> None:
                self.started = asyncio.Event()
                self.release = asyncio.Event()
                self.calls = 0

            async def complete(
                self,
                messages: list[dict[str, object]],
                tools: list[dict[str, object]],
            ) -> ModelResponse:
                self.calls += 1
                self.started.set()
                await self.release.wait()
                return ModelResponse(
                    tool_calls=(
                        ToolCall(call_id="never", name="echo", arguments={}),
                    )
                )

        session = self._session("pause-running")
        self.scheduler.submit(
            session.session_id,
            self._message(session, "message"),
            "normal",
            self.principal,
            1,
        )
        item = self.scheduler.next_action(set())
        self.assertIsNotNone(item)
        model = BlockingModel()
        registry = _Registry()
        task = asyncio.create_task(self._run(item, model, registry=registry))
        await model.started.wait()
        epoch = self.storage.set_paused(True, self.principal, paused_at=20)
        self.controls.on_pause(epoch)
        await asyncio.sleep(0)
        model.release.set()
        result = await task
        self.assertTrue(result.aborted)
        self.assertEqual(model.calls, 1)
        self.assertEqual(registry.handler.calls, [])
        self.assertEqual(
            self._rows("SELECT state FROM turns"),
            [("aborted",)],
        )
        self.assertEqual(
            self._rows("SELECT state FROM queue_items"),
            [("discarded",)],
        )
        self.storage.set_paused(False, self.principal)
        self.assertIsNone(self.scheduler.next_action(set()))

    async def test_finished_boot_blocks_runner_before_model_call(self) -> None:
        session = self._session("finished-boot")
        self.scheduler.submit(
            session.session_id,
            self._message(session, "message"),
            "normal",
            self.principal,
            1,
        )
        item = self.scheduler.next_action(set())
        self.assertIsNotNone(item)
        self.storage.finish_boot("boot-test", 90, clean_shutdown=True)
        model = _ScriptedModel((ModelResponse(text="Not called", finished=True),))
        with self.assertRaisesRegex(StorageError, "recovery_required"):
            await self._run(item, model)
        self.assertEqual(model.calls, [])
        self.assertEqual(self._rows("SELECT COUNT(*) FROM turns"), [(0,)])
        self.assertEqual(
            self._rows("SELECT state FROM queue_items"),
            [("running",)],
        )

    async def test_model_exception_persists_type_only_failure(self) -> None:
        session = self._session("model-error")
        self.scheduler.submit(
            session.session_id,
            self._message(session, "message"),
            "normal",
            self.principal,
            1,
        )
        item = self.scheduler.next_action(set())
        self.assertIsNotNone(item)
        model = _ScriptedModel((RuntimeError("private model text"),))
        with self.assertRaisesRegex(RuntimeError, "private model text"):
            await self._run(item, model)
        self.assertEqual(
            self._rows("SELECT state, error_code FROM turns"),
            [("failed", "turn:RuntimeError")],
        )
        self.assertEqual(
            self._rows("SELECT state, error_code FROM queue_items"),
            [("failed", "turn:RuntimeError")],
        )
        self.assertNotIn(
            "private model text",
            str(self._rows("SELECT error_code FROM turns")),
        )

    async def test_registration_failure_closes_turn_without_model_call(self) -> None:
        class FailingControls(TurnControlRegistry):
            def register(self, turn_id: str, abort_event: asyncio.Event) -> None:
                raise RuntimeError("injected registration failure")

        session = self._session("registration")
        self.scheduler.submit(
            session.session_id,
            self._message(session, "message"),
            "normal",
            self.principal,
            1,
        )
        item = self.scheduler.next_action(set())
        self.assertIsNotNone(item)
        model = _ScriptedModel((ModelResponse(text="Not called", finished=True),))
        with self.assertRaisesRegex(RuntimeError, "injected registration failure"):
            await self._run(item, model, runner=self._runner(FailingControls()))
        self.assertEqual(model.calls, [])
        self.assertEqual(
            self._rows("SELECT state, error_code FROM turns"),
            [("failed", "turn_state_conflict")],
        )
        self.assertEqual(
            self._rows("SELECT state FROM queue_items"),
            [("failed",)],
        )


if __name__ == "__main__":
    unittest.main()
