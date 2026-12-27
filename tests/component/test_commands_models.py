"""Component tests for command registry and model catalog."""

from __future__ import annotations

import unittest

from bloodclaw.commands.registry import (
    CommandRight,
    CommandSpec,
    Surface,
    default_registry,
)
from bloodclaw.models.catalog import (
    ModelAssignment,
    ModelCatalog,
    ModelRole,
    ThinkingError,
    ThinkingLevel,
    resolve_thinking,
)


class CommandRegistryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = default_registry()

    def test_resolve_by_name(self) -> None:
        spec = self.registry.resolve("help")
        self.assertIsNotNone(spec)
        assert spec is not None
        self.assertEqual(spec.name, "help")

    def test_resolve_by_alias(self) -> None:
        spec = self.registry.resolve("?")
        self.assertIsNotNone(spec)
        assert spec is not None
        self.assertEqual(spec.name, "help")

    def test_unknown_command_rejected(self) -> None:
        self.assertIsNone(self.registry.resolve("nonexistent"))
        self.assertFalse(self.registry.is_known("nonexistent"))

    def test_all_core_commands_registered(self) -> None:
        expected = [
            "help",
            "status",
            "model",
            "thinking",
            "reasoning",
            "abort",
            "cost",
            "pause",
            "resume",
            "btw",
            "side",
            "uncensored",
            "eval",
            "gateway",
        ]
        for name in expected:
            with self.subTest(name=name):
                self.assertTrue(self.registry.is_known(name))

    def test_duplicate_command_rejected(self) -> None:
        registry = default_registry()
        with self.assertRaises(ValueError):
            registry.register(CommandSpec(name="help", description="duplicate"))

    def test_surface_filtering(self) -> None:
        cli_commands = self.registry.for_surface(Surface.CLI)
        self.assertTrue(len(cli_commands) > 0)

    def test_btw_and_side_are_separate(self) -> None:
        """/btw und /side verändern die Hauptsession nicht."""
        btw = self.registry.resolve("btw")
        side = self.registry.resolve("side")
        self.assertIsNotNone(btw)
        self.assertIsNotNone(side)
        assert btw is not None
        assert side is not None
        self.assertNotEqual(btw.name, side.name)

    def test_uncensored_requires_owner(self) -> None:
        spec = self.registry.resolve("uncensored")
        self.assertIsNotNone(spec)
        assert spec is not None
        self.assertEqual(spec.right, CommandRight.OWNER)

    def test_uncensored_alias(self) -> None:
        spec = self.registry.resolve("uc")
        self.assertIsNotNone(spec)
        assert spec is not None
        self.assertEqual(spec.name, "uncensored")


class ThinkingResolutionTests(unittest.TestCase):
    def test_inline_directive_wins(self) -> None:
        result = resolve_thinking(
            inline=ThinkingLevel.HIGH,
            session_override=ThinkingLevel.LOW,
            agent_default=ThinkingLevel.MODERATE,
            global_default=ThinkingLevel.OFF,
        )
        self.assertEqual(result.level, ThinkingLevel.HIGH)
        self.assertEqual(result.source, "inline")

    def test_session_override_beats_agent_default(self) -> None:
        result = resolve_thinking(
            session_override=ThinkingLevel.MAX,
            agent_default=ThinkingLevel.LOW,
            global_default=ThinkingLevel.OFF,
        )
        self.assertEqual(result.level, ThinkingLevel.MAX)
        self.assertEqual(result.source, "session_override")

    def test_global_default_fallback(self) -> None:
        result = resolve_thinking(global_default=ThinkingLevel.MODERATE)
        self.assertEqual(result.level, ThinkingLevel.MODERATE)
        self.assertEqual(result.source, "global_default")

    def test_unsupported_explicit_rejected(self) -> None:
        with self.assertRaises(ThinkingError):
            resolve_thinking(
                inline=ThinkingLevel.ULTRA,
                supported_levels=(ThinkingLevel.OFF, ThinkingLevel.LOW),
            )

    def test_inherited_clamped_to_supported(self) -> None:
        """Geerbte Stufen werden auf die nächste unterstützte begrenzt."""
        result = resolve_thinking(
            agent_default=ThinkingLevel.MAX,
            supported_levels=(ThinkingLevel.OFF, ThinkingLevel.LOW),
        )
        self.assertTrue(result.clamped)
        self.assertEqual(result.original, ThinkingLevel.MAX)
        self.assertEqual(result.level, ThinkingLevel.LOW)

    def test_all_six_levels_defined(self) -> None:
        levels = list(ThinkingLevel)
        self.assertEqual(len(levels), 6)
        self.assertIn(ThinkingLevel.ULTRA, levels)


class ModelCatalogTests(unittest.TestCase):
    def test_all_eight_roles_defined(self) -> None:
        roles = list(ModelRole)
        self.assertEqual(len(roles), 8)

    def test_assign_and_get(self) -> None:
        catalog = ModelCatalog()
        catalog.assign(
            ModelAssignment(
                role=ModelRole.PRIMARY,
                provider="local",
                model="local-model",
                local=True,
            )
        )
        assignment = catalog.get(ModelRole.PRIMARY)
        self.assertIsNotNone(assignment)
        assert assignment is not None
        self.assertEqual(assignment.model, "local-model")
        self.assertTrue(assignment.local)

    def test_require_missing_role_raises(self) -> None:
        catalog = ModelCatalog()
        with self.assertRaises(ValueError) as ctx:
            catalog.require(ModelRole.TTS)
        self.assertIn("role_not_configured", str(ctx.exception))

    def test_all_roles_can_be_assigned(self) -> None:
        catalog = ModelCatalog()
        for role in ModelRole:
            catalog.assign(
                ModelAssignment(role=role, provider="test", model="test-model")
            )
        self.assertEqual(len(catalog.roles()), 8)


if __name__ == "__main__":
    unittest.main()
