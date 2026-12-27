"""Model roles and thinking level resolution.

All eight roles and six thinking levels are defined. Thinking resolution
follows: inline directive → session override → agent default → model
default → global default → provider fallback. Unsupported explicit levels
are rejected; inherited levels are clamped to the next supported level.
Ultra orchestrates via the same policy. Uncensored remains explicit and
visible.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class ModelRole(StrEnum):
    """The eight model roles."""

    PRIMARY = "primary"
    FALLBACK = "fallback"
    UTILITY = "utility"
    EMBEDDING = "embedding"
    DECISION = "decision"
    UNCENSORED = "uncensored"
    STT = "stt"
    TTS = "tts"


class ThinkingLevel(StrEnum):
    """The six thinking levels."""

    OFF = "off"
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    MAX = "max"
    ULTRA = "ultra"


_THINKING_ORDER = [
    ThinkingLevel.OFF,
    ThinkingLevel.LOW,
    ThinkingLevel.MODERATE,
    ThinkingLevel.HIGH,
    ThinkingLevel.MAX,
    ThinkingLevel.ULTRA,
]


class ThinkingError(ValueError):
    """Invalid thinking level."""


@dataclass(frozen=True)
class ThinkingResolution:
    """Result of thinking level resolution."""

    level: ThinkingLevel
    source: str
    clamped: bool = False
    original: ThinkingLevel | None = None


def _level_index(level: ThinkingLevel) -> int:
    return _THINKING_ORDER.index(level)


def resolve_thinking(
    *,
    inline: ThinkingLevel | None = None,
    session_override: ThinkingLevel | None = None,
    agent_default: ThinkingLevel | None = None,
    model_default: ThinkingLevel | None = None,
    global_default: ThinkingLevel = ThinkingLevel.OFF,
    supported_levels: tuple[ThinkingLevel, ...] | None = None,
) -> ThinkingResolution:
    """Resolve thinking level following the resolution chain.

    Inline directive → session override → agent default → model default →
    global default → provider fallback. Unsupported explicit levels are
    rejected; inherited levels are clamped to the next supported level.
    """
    supported = supported_levels or tuple(_THINKING_ORDER)

    # Determine the requested level and its source.
    if inline is not None:
        requested = inline
        source = "inline"
        explicit = True
    elif session_override is not None:
        requested = session_override
        source = "session_override"
        explicit = True
    elif agent_default is not None:
        requested = agent_default
        source = "agent_default"
        explicit = False
    elif model_default is not None:
        requested = model_default
        source = "model_default"
        explicit = False
    else:
        requested = global_default
        source = "global_default"
        explicit = False

    # Explicit unsupported levels are rejected.
    if explicit and requested not in supported:
        raise ThinkingError(f"unsupported_explicit_level:{requested.value}")

    # Inherited levels are clamped to the next supported level.
    if requested not in supported:
        requested_idx = _level_index(requested)
        for level in _THINKING_ORDER:
            if _level_index(level) >= requested_idx and level in supported:
                return ThinkingResolution(
                    level=level,
                    source=source,
                    clamped=True,
                    original=requested,
                )
        # No supported level at or above: clamp to highest supported.
        highest_supported = max(supported, key=_level_index)
        return ThinkingResolution(
            level=highest_supported,
            source=source,
            clamped=True,
            original=requested,
        )

    return ThinkingResolution(level=requested, source=source)


@dataclass(frozen=True)
class ModelAssignment:
    """Assignment of a model to a role."""

    role: ModelRole
    provider: str
    model: str
    local: bool = False


@dataclass
class ModelCatalog:
    """Shared model catalog for TUI, Web-UI, CLI, and channels."""

    _assignments: dict[ModelRole, ModelAssignment]

    def __init__(self) -> None:
        self._assignments = {}

    def assign(self, assignment: ModelAssignment) -> None:
        self._assignments[assignment.role] = assignment

    def get(self, role: ModelRole) -> ModelAssignment | None:
        return self._assignments.get(role)

    def roles(self) -> list[ModelRole]:
        return list(self._assignments.keys())

    def require(self, role: ModelRole) -> ModelAssignment:
        assignment = self._assignments.get(role)
        if assignment is None:
            raise ValueError(f"role_not_configured:{role.value}")
        return assignment
