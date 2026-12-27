"""Component tests for the tool dispatcher pipeline."""

from __future__ import annotations

import unittest

from bloodclaw.core.turn import ToolCall
from bloodclaw.policy.engine import (
    AutonomyLevel,
    Principal,
    RiskProfile,
    ToolPolicy,
)
from bloodclaw.tools.dispatcher import (
    ApprovalOutcome,
    ApprovalRequest,
    ApprovalResponse,
    ToolDispatcher,
)


class _Handler:
    """Test handler that records calls."""

    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    async def call(self, arguments: dict[str, object]) -> object:
        self.calls.append(arguments)
        return {"ok": True}


class _GrantApprovals:
    def __init__(self, revision: int = 0) -> None:
        self.revision = revision
        self.requests: list[ApprovalRequest] = []

    async def request(self, req: ApprovalRequest) -> ApprovalResponse:
        self.requests.append(req)
        return ApprovalResponse(outcome=ApprovalOutcome.GRANTED, revision=self.revision)


class _DenyApprovals:
    async def request(self, req: ApprovalRequest) -> ApprovalResponse:
        return ApprovalResponse(outcome=ApprovalOutcome.DENIED, revision=req.revision)


class _TimeoutApprovals:
    async def request(self, req: ApprovalRequest) -> ApprovalResponse:
        return ApprovalResponse(outcome=ApprovalOutcome.TIMEOUT, revision=req.revision)


def _profile(
    level: AutonomyLevel = AutonomyLevel.FULL,
    tools: ToolPolicy | None = None,
) -> RiskProfile:
    return RiskProfile(
        name="test",
        level=level,
        tools=tools or ToolPolicy(),
        forbidden_paths=(),
        workspace_only=False,
    )


def _principal() -> Principal:
    return Principal(subject="user1")


class DispatcherTests(unittest.IsolatedAsyncioTestCase):
    async def test_allowed_tool_executes(self) -> None:
        dispatcher = ToolDispatcher(_profile(), _principal())
        handler = _Handler()
        call = ToolCall(call_id="c1", name="runtime_info", arguments={})
        result = await dispatcher.dispatch(call, handler)
        self.assertTrue(result.success)
        self.assertEqual(len(handler.calls), 1)

    async def test_excluded_tool_zero_executions(self) -> None:
        profile = _profile(tools=ToolPolicy(excluded_tools=("shell",)))
        dispatcher = ToolDispatcher(profile, _principal())
        handler = _Handler()
        call = ToolCall(call_id="c1", name="shell", arguments={"command": "ls"})
        result = await dispatcher.dispatch(call, handler)
        self.assertFalse(result.success)
        self.assertEqual(result.error, "tool_excluded")
        self.assertEqual(len(handler.calls), 0)

    async def test_full_with_always_ask_no_answer_zero_executions(self) -> None:
        """An unanswered always_ask blocks execution even under full autonomy."""
        profile = _profile(
            level=AutonomyLevel.FULL,
            tools=ToolPolicy(always_ask=("shell",)),
        )
        dispatcher = ToolDispatcher(
            profile, _principal(), approval_manager=_DenyApprovals()
        )
        handler = _Handler()
        call = ToolCall(call_id="c1", name="shell", arguments={"command": "ls"})
        result = await dispatcher.dispatch(call, handler)
        self.assertFalse(result.success)
        self.assertIn("approval_denied", result.error or "")
        self.assertEqual(len(handler.calls), 0)

    async def test_approval_timeout_zero_executions(self) -> None:
        profile = _profile(
            level=AutonomyLevel.SUPERVISED,
        )
        dispatcher = ToolDispatcher(
            profile, _principal(), approval_manager=_TimeoutApprovals()
        )
        handler = _Handler()
        call = ToolCall(call_id="c1", name="file_write", arguments={})
        result = await dispatcher.dispatch(call, handler)
        self.assertFalse(result.success)
        self.assertIn("approval_timeout", result.error or "")
        self.assertEqual(len(handler.calls), 0)

    async def test_unattended_always_ask_denied(self) -> None:
        profile = _profile(
            level=AutonomyLevel.FULL,
            tools=ToolPolicy(always_ask=("shell",)),
        )
        dispatcher = ToolDispatcher(profile, _principal(), unattended=True)
        handler = _Handler()
        call = ToolCall(call_id="c1", name="shell", arguments={"command": "ls"})
        result = await dispatcher.dispatch(call, handler)
        self.assertFalse(result.success)
        self.assertEqual(len(handler.calls), 0)

    async def test_no_receipt_for_failed_call(self) -> None:
        """Failed calls produce no success receipt."""
        profile = _profile(tools=ToolPolicy(excluded_tools=("shell",)))
        dispatcher = ToolDispatcher(profile, _principal())
        handler = _Handler()
        call = ToolCall(call_id="c1", name="shell", arguments={})
        await dispatcher.dispatch(call, handler)
        history = dispatcher.history()
        self.assertEqual(len(history), 1)
        self.assertIsNone(history[0].receipt)

    async def test_receipt_for_successful_call(self) -> None:
        dispatcher = ToolDispatcher(_profile(), _principal())
        handler = _Handler()
        call = ToolCall(call_id="c1", name="runtime_info", arguments={})
        await dispatcher.dispatch(call, handler)
        history = dispatcher.history()
        self.assertEqual(len(history), 1)
        self.assertIsNotNone(history[0].receipt)

    async def test_policy_change_during_approval_blocks_dispatch(self) -> None:
        """Honor policy changes between approval and dispatch."""
        profile = _profile(
            level=AutonomyLevel.SUPERVISED,
        )
        approvals = _GrantApprovals(revision=0)
        dispatcher = ToolDispatcher(profile, _principal(), approval_manager=approvals)

        # Simulate: policy changes after approval request but before dispatch.
        original_request = approvals.request

        async def request_and_change_profile(
            req: ApprovalRequest,
        ) -> ApprovalResponse:
            response = await original_request(req)
            # Change policy: now exclude the tool.
            dispatcher.update_profile(
                _profile(tools=ToolPolicy(excluded_tools=("file_write",)))
            )
            return response

        approvals.request = request_and_change_profile  # type: ignore[method-assign]

        handler = _Handler()
        call = ToolCall(call_id="c1", name="file_write", arguments={})
        result = await dispatcher.dispatch(call, handler)
        self.assertFalse(result.success)
        self.assertEqual(result.error, "policy_changed_during_approval")
        self.assertEqual(len(handler.calls), 0)

    async def test_approval_granted_executes(self) -> None:
        profile = _profile(level=AutonomyLevel.SUPERVISED)
        approvals = _GrantApprovals(revision=0)
        dispatcher = ToolDispatcher(profile, _principal(), approval_manager=approvals)
        handler = _Handler()
        call = ToolCall(call_id="c1", name="file_write", arguments={})
        result = await dispatcher.dispatch(call, handler)
        self.assertTrue(result.success)
        self.assertEqual(len(handler.calls), 1)
        self.assertEqual(len(approvals.requests), 1)

    async def test_path_deny_in_arguments(self) -> None:
        profile = _profile()
        # Re-enable default forbidden paths for this test.
        profile = RiskProfile(
            name="test",
            level=AutonomyLevel.FULL,
            forbidden_paths=("/etc",),
            workspace_only=False,
        )
        dispatcher = ToolDispatcher(profile, _principal())
        handler = _Handler()
        call = ToolCall(
            call_id="c1",
            name="file_read",
            arguments={"path": "/etc/passwd"},
        )
        result = await dispatcher.dispatch(call, handler)
        self.assertFalse(result.success)
        self.assertIn("path_deny", result.error or "")
        self.assertEqual(len(handler.calls), 0)

    async def test_command_deny_in_arguments(self) -> None:
        profile = _profile()
        dispatcher = ToolDispatcher(profile, _principal())
        handler = _Handler()
        call = ToolCall(
            call_id="c1",
            name="shell",
            arguments={"command": "python -c 'evil'"},
        )
        result = await dispatcher.dispatch(call, handler)
        self.assertFalse(result.success)
        self.assertIn("command_deny", result.error or "")
        self.assertEqual(len(handler.calls), 0)

    async def test_history_bounded(self) -> None:
        dispatcher = ToolDispatcher(_profile(), _principal(), max_history=3)
        handler = _Handler()
        for i in range(10):
            call = ToolCall(call_id=f"c{i}", name="runtime_info", arguments={})
            await dispatcher.dispatch(call, handler)
        self.assertEqual(len(dispatcher.history()), 3)

    async def test_visible_tools_filters_excluded(self) -> None:
        profile = _profile(tools=ToolPolicy(excluded_tools=("shell", "file_write")))
        dispatcher = ToolDispatcher(profile, _principal())
        visible = dispatcher.visible_tools(["runtime_info", "shell", "file_write"])
        self.assertEqual(visible, ["runtime_info"])


if __name__ == "__main__":
    unittest.main()
