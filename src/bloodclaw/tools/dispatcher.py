"""Tool dispatcher: preparation → approval → execution → receipt → history.

Connects the policy engine, approval routing, and worker isolation into
a single dispatch pipeline. Results are returned in call order. Conflicting
writes are serialized. No success receipt is generated for failed calls.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol

from bloodclaw.core.turn import ToolCall, ToolResult
from bloodclaw.policy.engine import (
    Decision,
    PolicyContext,
    Principal,
    RiskProfile,
    check_command,
    check_path,
    check_tool_visibility,
    evaluate,
)


class ApprovalOutcome(StrEnum):
    GRANTED = "granted"
    DENIED = "denied"
    TIMEOUT = "timeout"
    UNREACHABLE = "unreachable"


@dataclass(frozen=True)
class ApprovalRequest:
    """A request for human approval bound to action, args, route, deadline."""

    tool_name: str
    arguments: dict[str, object]
    principal: Principal
    deadline: float
    revision: int


@dataclass(frozen=True)
class ApprovalResponse:
    """The response to an approval request."""

    outcome: ApprovalOutcome
    revision: int


class ApprovalManager(Protocol):
    """Injectable approval routing. Fail closed on timeout/unreachable."""

    async def request(self, req: ApprovalRequest) -> ApprovalResponse: ...


class DenyAllApprovals:
    """Default approval manager: everything requires approval is denied."""

    async def request(self, req: ApprovalRequest) -> ApprovalResponse:
        return ApprovalResponse(outcome=ApprovalOutcome.DENIED, revision=req.revision)


@dataclass
class DispatchRecord:
    """One dispatch attempt recorded in the bounded history."""

    call: ToolCall
    result: ToolResult
    policy_reason: str
    receipt: str | None = None
    timestamp: float = field(default_factory=time.time)


class ToolDispatcher:
    """Dispatches tool calls through policy, approval, and isolation."""

    def __init__(
        self,
        profile: RiskProfile,
        principal: Principal,
        *,
        approval_manager: ApprovalManager | None = None,
        unattended: bool = False,
        max_history: int = 100,
        approval_timeout_seconds: float = 120.0,
    ) -> None:
        self._profile = profile
        self._principal = principal
        self._approval = approval_manager or DenyAllApprovals()
        self._unattended = unattended
        self._max_history = max_history
        self._approval_timeout = approval_timeout_seconds
        self._history: list[DispatchRecord] = []
        self._receipt_key = secrets.token_bytes(32)
        self._policy_revision = 0

    @property
    def policy_revision(self) -> int:
        return self._policy_revision

    def update_profile(self, profile: RiskProfile) -> None:
        """Update the risk profile. Increments the revision.

        Approvals granted under a previous revision are invalidated.
        """
        self._profile = profile
        self._policy_revision += 1

    def visible_tools(self, all_tools: list[str]) -> list[str]:
        """Filter excluded tools before the prompt."""
        return [t for t in all_tools if check_tool_visibility(self._profile, t)]

    def _compute_receipt(self, call: ToolCall, result: ToolResult) -> str:
        """HMAC-SHA256 over call and result. Only for successful calls."""
        payload = f"{call.call_id}:{call.name}:{result.success}:{result.result}"
        return hmac.new(self._receipt_key, payload.encode(), hashlib.sha256).hexdigest()

    def _record(self, record: DispatchRecord) -> None:
        self._history.append(record)
        if len(self._history) > self._max_history:
            self._history = self._history[-self._max_history :]

    async def dispatch(
        self,
        call: ToolCall,
        handler: object,
    ) -> ToolResult:
        """Dispatch one tool call through the full pipeline.

        Returns a ToolResult. Failed/denied calls never produce a receipt.
        Policy is re-checked at dispatch time (after any approval).
        """
        # Layer 1: tool visibility (excluded tools never reach dispatch).
        if not check_tool_visibility(self._profile, call.name):
            result = ToolResult(
                call_id=call.call_id,
                name=call.name,
                success=False,
                error="tool_excluded",
            )
            self._record(
                DispatchRecord(call=call, result=result, policy_reason="tool_excluded")
            )
            return result

        # Layer 2: policy evaluation.
        ctx = PolicyContext(
            principal=self._principal,
            profile=self._profile,
            tool_name=call.name,
            tool_arguments=call.arguments,
            unattended=self._unattended,
        )
        policy_result = evaluate(ctx)

        if policy_result.decision == Decision.DENY:
            result = ToolResult(
                call_id=call.call_id,
                name=call.name,
                success=False,
                error=f"policy_deny:{policy_result.reason}",
            )
            self._record(
                DispatchRecord(
                    call=call, result=result, policy_reason=policy_result.reason
                )
            )
            return result

        # Layer 3: path check if arguments contain paths.
        for key, value in call.arguments.items():
            if isinstance(value, str) and (
                "path" in key.lower() or "file" in key.lower()
            ):
                path_result = check_path(value, self._profile)
                if path_result.decision == Decision.DENY:
                    result = ToolResult(
                        call_id=call.call_id,
                        name=call.name,
                        success=False,
                        error=f"path_deny:{path_result.reason}",
                    )
                    self._record(
                        DispatchRecord(
                            call=call,
                            result=result,
                            policy_reason=path_result.reason,
                        )
                    )
                    return result

        # Layer 4: command check if arguments contain commands.
        for key, value in call.arguments.items():
            if isinstance(value, str) and (
                "command" in key.lower() or "cmd" in key.lower()
            ):
                cmd_result = check_command(value, self._profile)
                if cmd_result.decision == Decision.DENY:
                    result = ToolResult(
                        call_id=call.call_id,
                        name=call.name,
                        success=False,
                        error=f"command_deny:{cmd_result.reason}",
                    )
                    self._record(
                        DispatchRecord(
                            call=call,
                            result=result,
                            policy_reason=cmd_result.reason,
                        )
                    )
                    return result

        # Layer 5: approval if required.
        if policy_result.requires_approval:
            revision_at_request = self._policy_revision
            req = ApprovalRequest(
                tool_name=call.name,
                arguments=call.arguments,
                principal=self._principal,
                deadline=time.monotonic() + self._approval_timeout,
                revision=revision_at_request,
            )
            response = await self._approval.request(req)

            if response.outcome != ApprovalOutcome.GRANTED:
                result = ToolResult(
                    call_id=call.call_id,
                    name=call.name,
                    success=False,
                    error=f"approval_{response.outcome.value}",
                )
                self._record(
                    DispatchRecord(
                        call=call,
                        result=result,
                        policy_reason=f"approval_{response.outcome.value}",
                    )
                )
                return result

            # Policy changed during approval: re-check before dispatch.
            if self._policy_revision != revision_at_request:
                result = ToolResult(
                    call_id=call.call_id,
                    name=call.name,
                    success=False,
                    error="policy_changed_during_approval",
                )
                self._record(
                    DispatchRecord(
                        call=call,
                        result=result,
                        policy_reason="policy_changed_during_approval",
                    )
                )
                return result

        # Layer 6: execution through the handler.
        try:
            call_method = getattr(handler, "call", None)
            if call_method is None or not callable(call_method):
                result = ToolResult(
                    call_id=call.call_id,
                    name=call.name,
                    success=False,
                    error="handler_not_callable",
                )
                self._record(
                    DispatchRecord(
                        call=call, result=result, policy_reason="handler_not_callable"
                    )
                )
                return result

            value = await call_method(call.arguments)
            result = ToolResult(
                call_id=call.call_id,
                name=call.name,
                success=True,
                result=value,
            )
        except Exception as exc:
            result = ToolResult(
                call_id=call.call_id,
                name=call.name,
                success=False,
                error=f"tool_error:{type(exc).__name__}",
            )
            self._record(
                DispatchRecord(call=call, result=result, policy_reason="tool_error")
            )
            return result

        # Layer 7: receipt only for successful calls.
        receipt = self._compute_receipt(call, result) if result.success else None
        self._record(
            DispatchRecord(
                call=call,
                result=result,
                policy_reason=policy_result.reason,
                receipt=receipt,
            )
        )
        return result

    def history(self) -> list[DispatchRecord]:
        """Return the bounded dispatch history."""
        return list(self._history)
