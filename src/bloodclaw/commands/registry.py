"""Central command registry with names, aliases, surfaces, and rights.

All surfaces and aliases use the same dispatcher. No command may bypass
provenance, approvals, isolation, or budget. Unknown slash commands are
rejected locally.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class Surface(StrEnum):
    """Surfaces where a command is available."""

    CLI = "cli"
    TUI = "tui"
    TELEGRAM = "telegram"
    WEB = "web"
    ALL = "all"


class CommandRight(StrEnum):
    """Rights required to execute a command."""

    READ = "read"
    WRITE = "write"
    ADMIN = "admin"
    OWNER = "owner"


@dataclass(frozen=True)
class CommandSpec:
    """Specification for one command."""

    name: str
    description: str
    aliases: tuple[str, ...] = ()
    surfaces: tuple[Surface, ...] = (Surface.ALL,)
    right: CommandRight = CommandRight.READ
    i18n_key: str = ""
    args: tuple[str, ...] = ()


@dataclass
class CommandRegistry:
    """Central registry for all commands across all surfaces."""

    _commands: dict[str, CommandSpec] = field(default_factory=dict)
    _alias_map: dict[str, str] = field(default_factory=dict)

    def register(self, spec: CommandSpec) -> None:
        if spec.name in self._commands:
            raise ValueError(f"duplicate_command:{spec.name}")
        self._commands[spec.name] = spec
        for alias in spec.aliases:
            if alias in self._alias_map:
                raise ValueError(f"duplicate_alias:{alias}")
            self._alias_map[alias] = spec.name

    def resolve(self, name_or_alias: str) -> CommandSpec | None:
        """Resolve a command name or alias. Returns None if unknown."""
        if name_or_alias in self._commands:
            return self._commands[name_or_alias]
        canonical = self._alias_map.get(name_or_alias)
        if canonical:
            return self._commands[canonical]
        return None

    def is_known(self, name_or_alias: str) -> bool:
        return self.resolve(name_or_alias) is not None

    def for_surface(self, surface: Surface) -> list[CommandSpec]:
        """List commands available on a surface."""
        result = []
        for spec in self._commands.values():
            if Surface.ALL in spec.surfaces or surface in spec.surfaces:
                result.append(spec)
        return result

    def all_commands(self) -> list[CommandSpec]:
        return list(self._commands.values())


def default_registry() -> CommandRegistry:
    """Create the default command registry with core commands."""
    registry = CommandRegistry()
    commands = [
        CommandSpec(
            name="help",
            description="Hilfe zu Befehlen",
            aliases=("?",),
            i18n_key="cmd.help",
        ),
        CommandSpec(
            name="status",
            description="Gateway-Status anzeigen",
            aliases=("s",),
            i18n_key="cmd.status",
        ),
        CommandSpec(
            name="model",
            description="Modell auswählen oder anzeigen",
            aliases=("m",),
            right=CommandRight.WRITE,
            i18n_key="cmd.model",
            args=("name",),
        ),
        CommandSpec(
            name="thinking",
            description="Denkstufe setzen",
            right=CommandRight.WRITE,
            i18n_key="cmd.thinking",
            args=("level",),
        ),
        CommandSpec(
            name="reasoning",
            description="Zusammenfassungen anzeigen",
            i18n_key="cmd.reasoning",
        ),
        CommandSpec(
            name="abort",
            description="Laufenden Turn abbrechen",
            aliases=("stop",),
            right=CommandRight.WRITE,
            i18n_key="cmd.abort",
        ),
        CommandSpec(
            name="cost",
            description="Kostenübersicht anzeigen",
            i18n_key="cmd.cost",
        ),
        CommandSpec(
            name="pause",
            description="Gateway pausieren",
            right=CommandRight.ADMIN,
            i18n_key="cmd.pause",
        ),
        CommandSpec(
            name="resume",
            description="Gateway fortsetzen",
            right=CommandRight.ADMIN,
            i18n_key="cmd.resume",
        ),
        CommandSpec(
            name="btw",
            description="Side-Thread öffnen (verändert Hauptsession nicht)",
            right=CommandRight.WRITE,
            i18n_key="cmd.btw",
            args=("message",),
        ),
        CommandSpec(
            name="side",
            description="Side-Thread öffnen (verändert Hauptsession nicht)",
            right=CommandRight.WRITE,
            i18n_key="cmd.side",
            args=("message",),
        ),
        CommandSpec(
            name="uncensored",
            description="Uncensored-Modus umschalten (explizit, sichtbar)",
            aliases=("uc",),
            right=CommandRight.OWNER,
            i18n_key="cmd.uncensored",
        ),
        CommandSpec(
            name="eval",
            description="Eval-Harness steuern",
            right=CommandRight.ADMIN,
            i18n_key="cmd.eval",
            args=("action",),
        ),
        CommandSpec(
            name="gateway",
            description="Gateway-Verwaltung",
            right=CommandRight.ADMIN,
            i18n_key="cmd.gateway",
            args=("action",),
        ),
    ]
    for cmd in commands:
        registry.register(cmd)
    return registry
