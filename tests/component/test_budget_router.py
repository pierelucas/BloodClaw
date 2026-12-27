"""Component tests for budget enforcement and provider routing."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from bloodclaw.providers.router import (
    ProviderCapabilities,
    ProviderProfile,
    RouteContext,
    RouteDecision,
    Router,
    check_route,
)
from bloodclaw.usage.budget import (
    BudgetEnforcer,
    BudgetError,
    BudgetLimits,
    TokenUsage,
)


class BudgetTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ledger = Path(self._tmp.name) / "costs.jsonl"

    def test_reserve_within_budget(self) -> None:
        enforcer = BudgetEnforcer(BudgetLimits(daily_usd=10.0), self.ledger)
        reservation = enforcer.check_and_reserve(1.0)
        self.assertIsNotNone(reservation.reservation_id)

    def test_daily_limit_blocks(self) -> None:
        enforcer = BudgetEnforcer(
            BudgetLimits(daily_usd=1.0, on_limit="block"), self.ledger
        )
        enforcer.check_and_reserve(0.5)
        enforcer.check_and_reserve(0.5)
        with self.assertRaises(BudgetError) as ctx:
            enforcer.check_and_reserve(0.1)
        self.assertIn("daily_limit_exceeded", str(ctx.exception))

    def test_exactly_one_of_two_competing_requests(self) -> None:
        """Bei Restbudget für einen Aufruf darf exakt eine von zwei starten."""
        enforcer = BudgetEnforcer(
            BudgetLimits(daily_usd=1.0, on_limit="block"), self.ledger
        )
        r1 = enforcer.check_and_reserve(1.0)
        with self.assertRaises(BudgetError):
            enforcer.check_and_reserve(0.01)
        enforcer.reconcile(
            r1,
            TokenUsage(input_tokens=100, output_tokens=50, cost_usd=0.5),
            provider="test",
            model="test-model",
            role="primary",
        )
        # After reconciliation, budget is available again.
        r2 = enforcer.check_and_reserve(0.4)
        self.assertIsNotNone(r2)

    def test_monthly_limit_blocks(self) -> None:
        enforcer = BudgetEnforcer(
            BudgetLimits(monthly_usd=1.0, on_limit="block"), self.ledger
        )
        enforcer.check_and_reserve(1.0)
        with self.assertRaises(BudgetError) as ctx:
            enforcer.check_and_reserve(0.01)
        self.assertIn("monthly_limit_exceeded", str(ctx.exception))

    def test_warn_mode_allows_overage(self) -> None:
        enforcer = BudgetEnforcer(
            BudgetLimits(daily_usd=1.0, on_limit="warn"), self.ledger
        )
        enforcer.check_and_reserve(1.0)
        # Warn mode doesn't block.
        r = enforcer.check_and_reserve(0.5)
        self.assertIsNotNone(r)

    def test_reconcile_records_usage(self) -> None:
        enforcer = BudgetEnforcer(BudgetLimits(daily_usd=10.0), self.ledger)
        r = enforcer.check_and_reserve(1.0)
        enforcer.reconcile(
            r,
            TokenUsage(input_tokens=100, output_tokens=50, cost_usd=0.05),
            provider="openai",
            model="gpt-4",
            role="primary",
        )
        status = enforcer.status()
        self.assertAlmostEqual(status["spent_today_usd"], 0.05)

    def test_reconcile_failed_books_conservatively(self) -> None:
        """Unbekannter Verbrauch wird konservativ zum Maximum gebucht."""
        enforcer = BudgetEnforcer(BudgetLimits(daily_usd=10.0), self.ledger)
        r = enforcer.check_and_reserve(0.5)
        enforcer.reconcile_failed(r)
        status = enforcer.status()
        self.assertAlmostEqual(status["spent_today_usd"], 0.5)

    def test_unpriced_tokens_visible(self) -> None:
        enforcer = BudgetEnforcer(BudgetLimits(daily_usd=10.0), self.ledger)
        r = enforcer.check_and_reserve(0.0)
        enforcer.reconcile(
            r,
            TokenUsage(
                input_tokens=1000,
                output_tokens=500,
                cost_usd=None,
                pricing_available=False,
            ),
            provider="local",
            model="local-model",
            role="primary",
        )
        status = enforcer.status()
        self.assertEqual(status["unpriced_tokens_today"], 1500)

    def test_remaining_today(self) -> None:
        enforcer = BudgetEnforcer(BudgetLimits(daily_usd=10.0), self.ledger)
        r = enforcer.check_and_reserve(2.0)
        remaining = enforcer.remaining_today()
        self.assertIsNotNone(remaining)
        assert remaining is not None
        self.assertAlmostEqual(remaining, 8.0)
        enforcer.reconcile_failed(r)


class RouterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.profiles = {
            "local": ProviderProfile(
                name="local",
                model="local-model",
                capabilities=ProviderCapabilities(
                    streaming=True, tool_calls=True, local=True
                ),
                data_sharing_allowed=True,
            ),
            "api": ProviderProfile(
                name="api",
                model="api-model",
                capabilities=ProviderCapabilities(
                    streaming=True, tool_calls=True, local=False
                ),
                data_sharing_allowed=True,
                max_cost_per_call_usd=0.05,
            ),
            "basic": ProviderProfile(
                name="basic",
                model="basic-model",
                capabilities=ProviderCapabilities(
                    streaming=False, tool_calls=False, local=False
                ),
                data_sharing_allowed=False,
            ),
        }
        self.router = Router(self.profiles)

    def test_local_only_blocks_api(self) -> None:
        """Bei local_only und ausgefallenem Worker findet kein API-Aufruf statt."""
        ctx = RouteContext(local_only=True)
        result = check_route(self.profiles["api"], ctx)
        self.assertEqual(result.decision, RouteDecision.DENY_LOCAL_ONLY)

    def test_local_only_allows_local(self) -> None:
        ctx = RouteContext(local_only=True)
        result = check_route(self.profiles["local"], ctx)
        self.assertEqual(result.decision, RouteDecision.ALLOW)

    def test_streaming_required_blocks_basic(self) -> None:
        ctx = RouteContext(requires_streaming=True)
        result = check_route(self.profiles["basic"], ctx)
        self.assertEqual(result.decision, RouteDecision.DENY_CAPABILITY)

    def test_tool_calls_required_blocks_basic(self) -> None:
        ctx = RouteContext(requires_tool_calls=True)
        result = check_route(self.profiles["basic"], ctx)
        self.assertEqual(result.decision, RouteDecision.DENY_CAPABILITY)

    def test_data_sharing_denied(self) -> None:
        ctx = RouteContext(data_classification="private")
        result = check_route(self.profiles["basic"], ctx)
        self.assertEqual(result.decision, RouteDecision.DENY_DATA_SHARING)

    def test_cost_limit_denied(self) -> None:
        ctx = RouteContext(max_cost_usd=1.0)
        result = check_route(self.profiles["api"], ctx)
        self.assertEqual(result.decision, RouteDecision.DENY_COST)

    def test_unknown_profile_denied(self) -> None:
        ctx = RouteContext()
        result = self.router.resolve("nonexistent", ctx)
        self.assertEqual(result.decision, RouteDecision.DENY_CAPABILITY)
        self.assertEqual(result.reason, "unknown_profile")

    def test_fallback_on_capability_error(self) -> None:
        """Fehler vor Ausgabe darf zum zulässigen Ersatz führen."""
        self.profiles["basic"] = ProviderProfile(
            name="basic",
            model="basic-model",
            capabilities=ProviderCapabilities(streaming=False, tool_calls=False),
            data_sharing_allowed=True,
            fallback_chain=("api",),
        )
        router = Router(self.profiles)
        ctx = RouteContext(
            requires_streaming=True,
            data_classification="public",
            max_cost_usd=0.01,
        )
        result, attempted = router.resolve_with_fallback("basic", ctx)
        self.assertEqual(result.decision, RouteDecision.ALLOW)
        self.assertEqual(attempted, ["basic", "api"])

    def test_no_fallback_on_data_sharing_violation(self) -> None:
        """Datenschutzverletzungen führen nicht zum Fallback."""
        self.profiles["basic"] = ProviderProfile(
            name="basic",
            model="basic-model",
            capabilities=ProviderCapabilities(streaming=True, tool_calls=True),
            data_sharing_allowed=False,
            fallback_chain=("api",),
        )
        router = Router(self.profiles)
        ctx = RouteContext(data_classification="private")
        result, attempted = router.resolve_with_fallback("basic", ctx)
        self.assertEqual(result.decision, RouteDecision.DENY_CAPABILITY)
        self.assertEqual(attempted, ["basic"])

    def test_no_fallback_on_local_only(self) -> None:
        self.profiles["api"] = ProviderProfile(
            name="api",
            model="api-model",
            capabilities=ProviderCapabilities(
                streaming=True, tool_calls=True, local=False
            ),
            data_sharing_allowed=True,
            fallback_chain=("local",),
        )
        router = Router(self.profiles)
        ctx = RouteContext(local_only=True)
        result, attempted = router.resolve_with_fallback("api", ctx)
        self.assertEqual(result.decision, RouteDecision.DENY_CAPABILITY)
        self.assertEqual(attempted, ["api"])


if __name__ == "__main__":
    unittest.main()
