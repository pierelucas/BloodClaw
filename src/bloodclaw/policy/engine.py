"""Policy engine: combines identity, autonomy, tool overrides, and scope.

Policy is enforced in code, not in prompts. Every layer fails closed:
an error or ambiguity results in denial. `full` does not override
`always_ask`, `forbidden_paths`, `forbidden_commands`, or the sandbox.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path


class AutonomyLevel(StrEnum):
    READONLY = "readonly"
    SUPERVISED = "supervised"
    FULL = "full"


class Decision(StrEnum):
    ALLOW = "allow"
    DENY = "deny"
    ASK = "ask"


class PolicyError(RuntimeError):
    """Stable policy error code."""


# Standard forbidden paths: system roots and credential locations.
DEFAULT_FORBIDDEN_PATHS: tuple[str, ...] = (
    "/etc",
    "/boot",
    "/proc",
    "/sys",
    "/dev",
    "/root",
)

DEFAULT_FORBIDDEN_COMMANDS: tuple[str, ...] = (
    "rm",
    "dd",
    "mkfs",
    "shutdown",
    "reboot",
    "halt",
    "poweroff",
)

# Inline interpreter execution is always blocked.
INLINE_INTERPRETER_PATTERNS: tuple[str, ...] = (
    "python -c",
    "python3 -c",
    "node -e",
    "python -m pip",
    "python3 -m pip",
    "bash -c",
    "sh -c",
)


@dataclass(frozen=True)
class ToolPolicy:
    """Per-tool override lists on a risk profile."""

    auto_approve: tuple[str, ...] = ()
    always_ask: tuple[str, ...] = ()
    excluded_tools: tuple[str, ...] = ()


@dataclass(frozen=True)
class RiskProfile:
    """Named autonomy profile for an agent."""

    name: str
    level: AutonomyLevel = AutonomyLevel.SUPERVISED
    tools: ToolPolicy = field(default_factory=ToolPolicy)
    allowed_commands: tuple[str, ...] = ()
    forbidden_commands: tuple[str, ...] = DEFAULT_FORBIDDEN_COMMANDS
    forbidden_paths: tuple[str, ...] = DEFAULT_FORBIDDEN_PATHS
    allowed_roots: tuple[str, ...] = ()
    workspace_only: bool = True


@dataclass(frozen=True)
class Principal:
    """Authenticated identity making a request."""

    subject: str
    role: str = "owner"
    channel: str = "cli"


@dataclass(frozen=True)
class PolicyContext:
    """Everything needed for a policy decision."""

    principal: Principal
    profile: RiskProfile
    tool_name: str
    tool_arguments: dict[str, object]
    unattended: bool = False


@dataclass(frozen=True)
class PolicyResult:
    """The outcome of a policy check."""

    decision: Decision
    reason: str
    requires_approval: bool = False


def _is_excluded(profile: RiskProfile, tool_name: str) -> bool:
    excluded = profile.tools.excluded_tools
    return tool_name in excluded or "*" in excluded


def _is_always_ask(profile: RiskProfile, tool_name: str) -> bool:
    return tool_name in profile.tools.always_ask or "*" in profile.tools.always_ask


def _is_auto_approve(profile: RiskProfile, tool_name: str) -> bool:
    return tool_name in profile.tools.auto_approve


def check_tool_visibility(profile: RiskProfile, tool_name: str) -> bool:
    """Excluded tools are removed before the prompt and re-checked at dispatch."""
    return not _is_excluded(profile, tool_name)


def evaluate(ctx: PolicyContext) -> PolicyResult:
    """Evaluate a tool call against the policy. Fail closed on any error."""
    profile = ctx.profile
    tool = ctx.tool_name

    # Layer 2: excluded tools are never available.
    if _is_excluded(profile, tool):
        return PolicyResult(decision=Decision.DENY, reason="tool_excluded")

    # Layer 2: always_ask overrides everything, including `full`.
    if _is_always_ask(profile, tool):
        if ctx.unattended:
            return PolicyResult(decision=Decision.DENY, reason="unattended_always_ask")
        return PolicyResult(
            decision=Decision.ASK,
            reason="always_ask",
            requires_approval=True,
        )

    # Layer 2: autonomy level.
    if profile.level == AutonomyLevel.READONLY:
        return PolicyResult(decision=Decision.DENY, reason="readonly_profile")

    if profile.level == AutonomyLevel.SUPERVISED:
        if _is_auto_approve(profile, tool):
            return PolicyResult(decision=Decision.ALLOW, reason="auto_approve")
        if ctx.unattended:
            return PolicyResult(
                decision=Decision.DENY, reason="unattended_requires_approval"
            )
        return PolicyResult(
            decision=Decision.ASK,
            reason="supervised_default",
            requires_approval=True,
        )

    # FULL: allowed unless always_ask (already handled above).
    return PolicyResult(decision=Decision.ALLOW, reason="full_profile")


def resolve_path(path: str, profile: RiskProfile) -> Path:
    """Resolve symlinks before checking. Returns the resolved absolute path."""
    p = Path(path)
    if not p.is_absolute():
        raise PolicyError("relative_path")
    try:
        resolved = p.resolve(strict=False)
    except (OSError, RuntimeError) as exc:
        raise PolicyError(f"path_resolution:{exc}") from exc
    return resolved


def check_path(path: str, profile: RiskProfile) -> PolicyResult:
    """Check a path against forbidden_paths and allowed_roots.

    Most specific prefix wins; at equal depth, deny wins. Symlinks are
    resolved before checking so a symlink cannot bypass a deny.
    """
    try:
        resolved = resolve_path(path, profile)
    except PolicyError as exc:
        return PolicyResult(decision=Decision.DENY, reason=str(exc))

    resolved_str = str(resolved)

    # Check forbidden paths (most specific match wins, deny wins at equality).
    best_forbidden: str | None = None
    for forbidden in profile.forbidden_paths:
        if resolved_str.startswith(forbidden):
            if best_forbidden is None or len(forbidden) > len(best_forbidden):
                best_forbidden = forbidden

    # Check allowed roots.
    best_allowed: str | None = None
    for root in profile.allowed_roots:
        if resolved_str.startswith(root):
            if best_allowed is None or len(root) > len(best_allowed):
                best_allowed = root

    # Deny wins at equal specificity.
    if best_forbidden is not None:
        if best_allowed is None or len(best_forbidden) >= len(best_allowed):
            return PolicyResult(decision=Decision.DENY, reason="forbidden_path")

    if profile.workspace_only and best_allowed is None:
        return PolicyResult(decision=Decision.DENY, reason="outside_workspace")

    return PolicyResult(decision=Decision.ALLOW, reason="path_ok")


def check_command(command: str, profile: RiskProfile) -> PolicyResult:
    """Check a shell command against the command policy."""
    # Inline interpreter execution is always blocked.
    for pattern in INLINE_INTERPRETER_PATTERNS:
        if pattern in command:
            return PolicyResult(decision=Decision.DENY, reason="inline_interpreter")

    # Extract the base command (first token).
    parts = command.strip().split()
    if not parts:
        return PolicyResult(decision=Decision.DENY, reason="empty_command")
    base = os.path.basename(parts[0])

    # Forbidden commands.
    for forbidden in profile.forbidden_commands:
        if base == forbidden or base.startswith(forbidden):
            return PolicyResult(decision=Decision.DENY, reason="forbidden_command")

    # Allowed commands is strict when non-empty.
    if profile.allowed_commands:
        if base not in profile.allowed_commands:
            return PolicyResult(decision=Decision.DENY, reason="not_in_allowlist")

    return PolicyResult(decision=Decision.ALLOW, reason="command_ok")
