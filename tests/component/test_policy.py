"""Component tests for the policy engine."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from bloodclaw.policy.engine import (
    AutonomyLevel,
    Decision,
    PolicyContext,
    Principal,
    RiskProfile,
    ToolPolicy,
    check_command,
    check_path,
    check_tool_visibility,
    evaluate,
)


def _ctx(
    profile: RiskProfile,
    tool: str = "test_tool",
    args: dict[str, object] | None = None,
    unattended: bool = False,
) -> PolicyContext:
    return PolicyContext(
        principal=Principal(subject="user1"),
        profile=profile,
        tool_name=tool,
        tool_arguments=args or {},
        unattended=unattended,
    )


class PolicyTests(unittest.TestCase):
    def test_excluded_tool_denied(self) -> None:
        profile = RiskProfile(
            name="test",
            level=AutonomyLevel.FULL,
            tools=ToolPolicy(excluded_tools=("shell",)),
        )
        result = evaluate(_ctx(profile, tool="shell"))
        self.assertEqual(result.decision, Decision.DENY)
        self.assertEqual(result.reason, "tool_excluded")

    def test_excluded_tool_not_visible(self) -> None:
        profile = RiskProfile(
            name="test",
            tools=ToolPolicy(excluded_tools=("shell", "file_write")),
        )
        self.assertFalse(check_tool_visibility(profile, "shell"))
        self.assertFalse(check_tool_visibility(profile, "file_write"))
        self.assertTrue(check_tool_visibility(profile, "runtime_info"))

    def test_wildcard_excluded(self) -> None:
        profile = RiskProfile(
            name="test",
            level=AutonomyLevel.FULL,
            tools=ToolPolicy(excluded_tools=("*",)),
        )
        result = evaluate(_ctx(profile, tool="anything"))
        self.assertEqual(result.decision, Decision.DENY)

    def test_always_ask_overrides_full(self) -> None:
        """always_ask sticht full — auch bei höchstem Autonomielevel."""
        profile = RiskProfile(
            name="test",
            level=AutonomyLevel.FULL,
            tools=ToolPolicy(always_ask=("shell",)),
        )
        result = evaluate(_ctx(profile, tool="shell"))
        self.assertEqual(result.decision, Decision.ASK)
        self.assertTrue(result.requires_approval)

    def test_always_ask_wildcard(self) -> None:
        profile = RiskProfile(
            name="test",
            level=AutonomyLevel.FULL,
            tools=ToolPolicy(always_ask=("*",)),
        )
        result = evaluate(_ctx(profile, tool="anything"))
        self.assertEqual(result.decision, Decision.ASK)

    def test_always_ask_unattended_denied(self) -> None:
        """Unbeaufsichtigte Läufe können sich nie selbst freigeben."""
        profile = RiskProfile(
            name="test",
            level=AutonomyLevel.FULL,
            tools=ToolPolicy(always_ask=("shell",)),
        )
        result = evaluate(_ctx(profile, tool="shell", unattended=True))
        self.assertEqual(result.decision, Decision.DENY)
        self.assertEqual(result.reason, "unattended_always_ask")

    def test_readonly_denies_everything(self) -> None:
        profile = RiskProfile(name="test", level=AutonomyLevel.READONLY)
        result = evaluate(_ctx(profile, tool="runtime_info"))
        self.assertEqual(result.decision, Decision.DENY)
        self.assertEqual(result.reason, "readonly_profile")

    def test_supervised_auto_approve(self) -> None:
        profile = RiskProfile(
            name="test",
            level=AutonomyLevel.SUPERVISED,
            tools=ToolPolicy(auto_approve=("runtime_info",)),
        )
        result = evaluate(_ctx(profile, tool="runtime_info"))
        self.assertEqual(result.decision, Decision.ALLOW)

    def test_supervised_default_asks(self) -> None:
        profile = RiskProfile(name="test", level=AutonomyLevel.SUPERVISED)
        result = evaluate(_ctx(profile, tool="file_write"))
        self.assertEqual(result.decision, Decision.ASK)
        self.assertTrue(result.requires_approval)

    def test_supervised_unattended_denied(self) -> None:
        profile = RiskProfile(name="test", level=AutonomyLevel.SUPERVISED)
        result = evaluate(_ctx(profile, tool="file_write", unattended=True))
        self.assertEqual(result.decision, Decision.DENY)
        self.assertEqual(result.reason, "unattended_requires_approval")

    def test_full_allows_by_default(self) -> None:
        profile = RiskProfile(name="test", level=AutonomyLevel.FULL)
        result = evaluate(_ctx(profile, tool="runtime_info"))
        self.assertEqual(result.decision, Decision.ALLOW)

    def test_forbidden_path_denied(self) -> None:
        profile = RiskProfile(name="test")
        result = check_path("/etc/passwd", profile)
        self.assertEqual(result.decision, Decision.DENY)
        self.assertEqual(result.reason, "forbidden_path")

    def test_path_outside_workspace_denied(self) -> None:
        profile = RiskProfile(name="test", workspace_only=True, allowed_roots=())
        result = check_path("/home/user/secret.txt", profile)
        self.assertEqual(result.decision, Decision.DENY)

    def test_path_in_allowed_roots(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            profile = RiskProfile(
                name="test",
                workspace_only=True,
                allowed_roots=(tmp,),
                forbidden_paths=(),
            )
            result = check_path(str(Path(tmp) / "file.txt"), profile)
            self.assertEqual(result.decision, Decision.ALLOW)

    def test_symlink_resolution_before_check(self) -> None:
        """Symlink-Auflösung vor Prüfung: ein Symlink umgeht kein Deny."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "target"
            target.mkdir()
            link = root / "link"
            link.symlink_to("/etc")
            profile = RiskProfile(name="test", forbidden_paths=("/etc",))
            result = check_path(str(link / "passwd"), profile)
            self.assertEqual(result.decision, Decision.DENY)

    def test_relative_path_rejected(self) -> None:
        profile = RiskProfile(name="test")
        result = check_path("relative/path", profile)
        self.assertEqual(result.decision, Decision.DENY)

    def test_forbidden_command_denied(self) -> None:
        profile = RiskProfile(name="test")
        result = check_command("rm -rf /", profile)
        self.assertEqual(result.decision, Decision.DENY)
        self.assertEqual(result.reason, "forbidden_command")

    def test_inline_interpreter_blocked(self) -> None:
        """Inline-Interpreter-Ausführung ist blockiert."""
        profile = RiskProfile(name="test")
        for cmd in (
            "python -c 'import os'",
            "python3 -c 'print(1)'",
            "node -e 'console.log(1)'",
            "python -m pip install evil",
            "bash -c 'evil'",
        ):
            with self.subTest(cmd=cmd):
                result = check_command(cmd, profile)
                self.assertEqual(result.decision, Decision.DENY)
                self.assertEqual(result.reason, "inline_interpreter")

    def test_allowed_commands_strict(self) -> None:
        profile = RiskProfile(name="test", allowed_commands=("ls", "cat"))
        result = check_command("ls -la", profile)
        self.assertEqual(result.decision, Decision.ALLOW)
        result = check_command("curl http://evil.com", profile)
        self.assertEqual(result.decision, Decision.DENY)
        self.assertEqual(result.reason, "not_in_allowlist")

    def test_empty_command_denied(self) -> None:
        profile = RiskProfile(name="test")
        result = check_command("", profile)
        self.assertEqual(result.decision, Decision.DENY)


if __name__ == "__main__":
    unittest.main()
