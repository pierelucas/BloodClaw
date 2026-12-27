"""Model provider routing with capability and cost checks.

Routing is checked before each attempt against capabilities, data sharing,
and costs. After the first visible token, tool call, or abort, no request
is replayed. Requested and actually-serving provider/model are attributed
separately.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from bloodclaw.core.turn import ModelResponse


class ProviderError(RuntimeError):
    """Stable provider error code."""


class RouteDecision(StrEnum):
    ALLOW = "allow"
    DENY_CAPABILITY = "deny_capability"
    DENY_DATA_SHARING = "deny_data_sharing"
    DENY_COST = "deny_cost"
    DENY_LOCAL_ONLY = "deny_local_only"


@dataclass(frozen=True)
class ProviderCapabilities:
    """What a provider/model combination supports."""

    streaming: bool = False
    tool_calls: bool = False
    local: bool = False


@dataclass(frozen=True)
class ProviderProfile:
    """A configured provider with capabilities and fallback chain."""

    name: str
    model: str
    capabilities: ProviderCapabilities
    max_cost_per_call_usd: float = 0.10
    data_sharing_allowed: bool = False
    fallback_chain: tuple[str, ...] = ()


@dataclass(frozen=True)
class RouteContext:
    """Context for a routing decision."""

    requires_streaming: bool = False
    requires_tool_calls: bool = False
    local_only: bool = False
    data_classification: str = "private"
    max_cost_usd: float = 0.10


@dataclass(frozen=True)
class RouteResult:
    """The outcome of a routing check."""

    decision: RouteDecision
    profile: ProviderProfile | None = None
    reason: str = ""


def check_route(
    profile: ProviderProfile,
    ctx: RouteContext,
) -> RouteResult:
    """Check a provider profile against the route context. Fail closed."""
    if ctx.requires_streaming and not profile.capabilities.streaming:
        return RouteResult(
            decision=RouteDecision.DENY_CAPABILITY,
            reason="streaming_not_supported",
        )
    if ctx.requires_tool_calls and not profile.capabilities.tool_calls:
        return RouteResult(
            decision=RouteDecision.DENY_CAPABILITY,
            reason="tool_calls_not_supported",
        )
    if ctx.local_only and not profile.capabilities.local:
        return RouteResult(
            decision=RouteDecision.DENY_LOCAL_ONLY,
            reason="local_only_violation",
        )
    if ctx.data_classification == "private" and not profile.data_sharing_allowed:
        return RouteResult(
            decision=RouteDecision.DENY_DATA_SHARING,
            reason="data_sharing_not_allowed",
        )
    if ctx.max_cost_usd > profile.max_cost_per_call_usd:
        return RouteResult(
            decision=RouteDecision.DENY_COST,
            reason="cost_limit_exceeded",
        )
    return RouteResult(decision=RouteDecision.ALLOW, profile=profile)


@dataclass
class ModelCallResult:
    """Result of a model call with attribution."""

    response: ModelResponse
    requested_provider: str
    requested_model: str
    serving_provider: str
    serving_model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float | None = None
    pricing_available: bool = True
    error: str | None = None
    replayed: bool = False


class ModelAdapter(Protocol):
    """Injectable model adapter interface."""

    async def complete(
        self,
        messages: list[dict[str, object]],
        tools: list[dict[str, object]],
    ) -> ModelResponse: ...


class Router:
    """Routes model calls through provider profiles with fallback chain.

    After the first visible token, tool call, or abort, no request is
    replayed to a fallback provider.
    """

    def __init__(self, profiles: dict[str, ProviderProfile]) -> None:
        self._profiles = profiles

    def resolve(
        self,
        profile_name: str,
        ctx: RouteContext,
    ) -> RouteResult:
        """Resolve a provider profile against the route context."""
        profile = self._profiles.get(profile_name)
        if profile is None:
            return RouteResult(
                decision=RouteDecision.DENY_CAPABILITY,
                reason="unknown_profile",
            )
        return check_route(profile, ctx)

    def resolve_with_fallback(
        self,
        profile_name: str,
        ctx: RouteContext,
    ) -> tuple[RouteResult, list[str]]:
        """Resolve with fallback chain. Returns (result, attempted_profiles)."""
        attempted: list[str] = []
        current = profile_name
        visited: set[str] = set()

        while current and current not in visited:
            visited.add(current)
            attempted.append(current)
            result = self.resolve(current, ctx)
            if result.decision == RouteDecision.ALLOW:
                return result, attempted
            profile = self._profiles.get(current)
            if profile is None:
                break
            # Only fall back on capability/cost errors before any output.
            if result.decision in (
                RouteDecision.DENY_CAPABILITY,
                RouteDecision.DENY_COST,
            ):
                current = profile.fallback_chain[0] if profile.fallback_chain else ""
            else:
                # Data sharing and local_only violations don't fall back.
                break

        return RouteResult(
            decision=RouteDecision.DENY_CAPABILITY,
            reason="all_profiles_rejected",
        ), attempted
