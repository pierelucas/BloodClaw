"""Storage/loop integration with manually assembled TurnResult messages.

GatewayTurnRunner, TurnEvent, and queue completion intentionally arrive later.
This suite proves the AP-2.3A persistence primitives, not productive dispatch.
"""

from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from bloodclaw.core.turn import ToolCall, TurnInput, run_turn
from bloodclaw.eval.replay import ScriptedModel, ScriptedStep
from bloodclaw.gateway.identity import PrincipalRegistry
from bloodclaw.storage.worker import (
    IncomingMessage,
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

    def definition(self) -> dict[str, object]:
        return {"name": self.name, "description": "Synthetic test echo"}

    async def call(self, arguments: dict[str, object]) -> object:
        return {"echo": arguments.get("value")}


class _Registry:
    def __init__(self) -> None:
        self._handler = _EchoHandler()

    def get(self, name: str) -> _EchoHandler | None:
        return self._handler if name == self._handler.name else None

    def definitions(self) -> list[dict[str, object]]:
        return [self._handler.definition()]


class TurnPersistenceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.db_path = Path(self._tmp.name) / "turn.sqlite"
        counts: dict[str, int] = {}

        def id_factory(prefix: str) -> str:
            counts[prefix] = counts.get(prefix, 0) + 1
            return f"{prefix}-{counts[prefix]}"

        self.storage = Storage(self.db_path, id_factory=id_factory)
        self.storage.open()
        self.addCleanup(self.storage.close)
        self.principal = PrincipalRegistry(self.storage).initialize_local_owner(
            uid=1000, created_at=1
        )

    def _session(self, conversation: str = "integration") -> SessionRecord:
        return self.storage.ensure_session(
            SessionKey("integration", "cli", conversation, ""),
            self.principal,
            created_at=1,
        )

    def _begin_user_turn(
        self, session: SessionRecord, message_id: str = "user-1"
    ) -> str:
        self.assertEqual(
            self.storage.accept_message(
                IncomingMessage(message_id, session.key, "user", "Hello"),
                self.principal,
                created_at=1,
            ),
            (True, 1),
        )
        return self.storage.begin_turn(
            session.session_id,
            self.principal,
            None,
            1,
            message_id=message_id,
        )

    async def test_tool_pair_shares_turn_id(self) -> None:
        session = self._session()
        turn_id = self._begin_user_turn(session)
        call = ToolCall(call_id="call-1", name="echo", arguments={"value": "synthetic"})
        model = ScriptedModel(
            (
                ScriptedStep(tool_calls=(call,)),
                ScriptedStep(text="Done", finished=True),
            )
        )

        result = await run_turn(
            TurnInput(user_input="Hello", session_id=session.session_id),
            model,
            _Registry(),
            _FixedClock(),
        )

        self.assertEqual(result.session_id, session.session_id)
        self.assertEqual(result.responses, ("Done",))
        self.assertEqual(result.tool_calls, (call,))
        self.assertEqual(len(result.tool_results), 1)
        tool_result = result.tool_results[0]
        self.assertTrue(tool_result.success)
        messages = (
            IncomingMessage(
                "assistant-call-1",
                session.key,
                "assistant",
                json.dumps(
                    {
                        "call_id": call.call_id,
                        "name": call.name,
                        "arguments": call.arguments,
                    },
                    sort_keys=True,
                ),
                role="assistant",
                provenance="agent",
                turn_id=turn_id,
            ),
            IncomingMessage(
                "tool-result-1",
                session.key,
                "echo",
                json.dumps(
                    {
                        "call_id": tool_result.call_id,
                        "success": tool_result.success,
                        "result": tool_result.result,
                    },
                    sort_keys=True,
                ),
                role="tool",
                provenance="agent",
                turn_id=turn_id,
            ),
            IncomingMessage(
                "assistant-final-1",
                session.key,
                "assistant",
                result.responses[0],
                role="assistant",
                provenance="agent",
                turn_id=turn_id,
            ),
        )
        self.storage.record_turn(
            turn_id,
            session.session_id,
            messages,
            self.principal,
            state="completed",
            ended_at=2,
            error_code=result.error,
        )

        conn = sqlite3.connect(str(self.db_path))
        try:
            rows = conn.execute(
                "SELECT message_id, seq, role, turn_id FROM messages ORDER BY seq"
            ).fetchall()
            turn = conn.execute(
                "SELECT state, ended_at, error_code, boot_id FROM turns "
                "WHERE turn_id = ?",
                (turn_id,),
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(
            rows,
            [
                ("user-1", 1, "user", turn_id),
                ("assistant-call-1", 2, "assistant", turn_id),
                ("tool-result-1", 3, "tool", turn_id),
                ("assistant-final-1", 4, "assistant", turn_id),
            ],
        )
        self.assertEqual(turn, ("completed", 2, None, None))
        stats = self.storage.stats(self.principal)
        self.assertEqual(stats["messages"], 4)
        self.assertEqual(stats["turns"], 1)
        self.assertEqual(stats["next_message_seq"], 5)
        self.assertEqual(stats["max_message_seq"], 4)

    async def test_unknown_result_session_rolls_back_manual_messages(self) -> None:
        session = self._session()
        turn_id = self._begin_user_turn(session)
        model = ScriptedModel((ScriptedStep(text="Done", finished=True),))
        result = await run_turn(
            TurnInput(user_input="Hello", session_id=session.session_id),
            model,
            _Registry(),
            _FixedClock(),
        )
        message = IncomingMessage(
            "assistant-1",
            session.key,
            "assistant",
            result.responses[0],
            role="assistant",
            provenance="agent",
            turn_id=turn_id,
        )

        with self.assertRaises(StorageError) as ctx:
            self.storage.record_turn(
                turn_id,
                "sess-missing",
                (message,),
                self.principal,
                state="completed",
                ended_at=2,
            )
        self.assertEqual(str(ctx.exception), "invalid_session")
        self.assertEqual(self.storage.stats(self.principal)["messages"], 1)
        self.assertEqual(self.storage.stats(self.principal)["next_message_seq"], 2)
        conn = sqlite3.connect(str(self.db_path))
        try:
            self.assertEqual(
                conn.execute(
                    "SELECT state FROM turns WHERE turn_id = ?", (turn_id,)
                ).fetchone(),
                ("open",),
            )
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
