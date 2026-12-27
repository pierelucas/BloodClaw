"""Atomic budget reservation and cost tracking.

Daily (UTC) and monthly limits are checked before each call. Budget is
reserved atomically before the call and reconciled after the response.
Unknown consumption is booked conservatively. Unpriced tokens remain
visible; a limit below unpriced usage is not a cost guarantee.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class BudgetError(RuntimeError):
    """Stable budget error code."""


@dataclass(frozen=True)
class BudgetLimits:
    """Configured budget limits."""

    daily_usd: float | None = None
    monthly_usd: float | None = None
    on_limit: str = "block"  # "block" or "warn"
    warn_threshold: float = 0.8


@dataclass(frozen=True)
class TokenUsage:
    """Token consumption for one model call."""

    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float | None = None
    pricing_available: bool = True

    @property
    def unpriced_tokens(self) -> int:
        if self.pricing_available:
            return 0
        return self.input_tokens + self.output_tokens


@dataclass
class BudgetReservation:
    """An atomic budget reservation before a model call."""

    reservation_id: str
    max_cost_usd: float
    created_at: float = field(default_factory=time.time)


@dataclass
class UsageEntry:
    """One append-only usage record."""

    timestamp: str
    provider: str
    model: str
    role: str
    input_tokens: int
    output_tokens: int
    cost_usd: float | None
    pricing_available: bool
    unpriced_tokens: int


class BudgetEnforcer:
    """Atomic budget reservation and reconciliation.

    Before a call: reserve the maximum possible cost atomically.
    After the response: reconcile with actual usage.
    Unknown consumption is booked conservatively (at the reserved maximum).
    """

    def __init__(
        self,
        limits: BudgetLimits,
        ledger_path: Path,
        *,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._limits = limits
        self._ledger_path = ledger_path
        self._reservations: dict[str, BudgetReservation] = {}
        self._clock: Callable[[], float] = clock or time.time

    def _today_utc(self) -> str:
        now = datetime.fromtimestamp(self._clock(), UTC)
        return now.strftime("%Y-%m-%d")

    def _month_utc(self) -> str:
        now = datetime.fromtimestamp(self._clock(), UTC)
        return now.strftime("%Y-%m")

    def _read_ledger(self) -> list[UsageEntry]:
        if not self._ledger_path.exists():
            return []
        entries: list[UsageEntry] = []
        with self._ledger_path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                data = json.loads(line)
                entries.append(
                    UsageEntry(
                        timestamp=data["timestamp"],
                        provider=data["provider"],
                        model=data["model"],
                        role=data["role"],
                        input_tokens=data["input_tokens"],
                        output_tokens=data["output_tokens"],
                        cost_usd=data.get("cost_usd"),
                        pricing_available=data.get("pricing_available", True),
                        unpriced_tokens=data.get("unpriced_tokens", 0),
                    )
                )
        return entries

    def _append_ledger(self, entry: UsageEntry) -> None:
        self._ledger_path.parent.mkdir(parents=True, exist_ok=True)
        with self._ledger_path.open("a", encoding="utf-8") as f:
            f.write(
                json.dumps(
                    {
                        "timestamp": entry.timestamp,
                        "provider": entry.provider,
                        "model": entry.model,
                        "role": entry.role,
                        "input_tokens": entry.input_tokens,
                        "output_tokens": entry.output_tokens,
                        "cost_usd": entry.cost_usd,
                        "pricing_available": entry.pricing_available,
                        "unpriced_tokens": entry.unpriced_tokens,
                    }
                )
                + "\n"
            )

    def _spent_today(self) -> float:
        today = self._today_utc()
        total = 0.0
        for entry in self._read_ledger():
            if entry.timestamp.startswith(today) and entry.cost_usd is not None:
                total += entry.cost_usd
        return total

    def _spent_month(self) -> float:
        month = self._month_utc()
        total = 0.0
        for entry in self._read_ledger():
            if entry.timestamp.startswith(month) and entry.cost_usd is not None:
                total += entry.cost_usd
        return total

    def _unpriced_today(self) -> int:
        today = self._today_utc()
        total = 0
        for entry in self._read_ledger():
            if entry.timestamp.startswith(today):
                total += entry.unpriced_tokens
        return total

    def check_and_reserve(self, max_cost_usd: float) -> BudgetReservation:
        """Atomically check limits and reserve budget before a call.

        Raises BudgetError if the limit would be exceeded (block mode).
        Returns a reservation that must be reconciled after the call.
        """
        spent_today = self._spent_today()
        spent_month = self._spent_month()
        reserved_today = sum(r.max_cost_usd for r in self._reservations.values())

        if self._limits.daily_usd is not None:
            projected = spent_today + reserved_today + max_cost_usd
            if projected > self._limits.daily_usd:
                if self._limits.on_limit == "block":
                    raise BudgetError("daily_limit_exceeded")

        if self._limits.monthly_usd is not None:
            projected = spent_month + reserved_today + max_cost_usd
            if projected > self._limits.monthly_usd:
                if self._limits.on_limit == "block":
                    raise BudgetError("monthly_limit_exceeded")

        import secrets

        reservation = BudgetReservation(
            reservation_id=secrets.token_hex(8),
            max_cost_usd=max_cost_usd,
        )
        self._reservations[reservation.reservation_id] = reservation
        return reservation

    def reconcile(
        self,
        reservation: BudgetReservation,
        usage: TokenUsage,
        *,
        provider: str,
        model: str,
        role: str,
    ) -> None:
        """Reconcile a reservation with actual usage after the response.

        Unknown consumption (no response) is booked conservatively at the
        reserved maximum.
        """
        self._reservations.pop(reservation.reservation_id, None)

        now = datetime.fromtimestamp(self._clock(), UTC)
        entry = UsageEntry(
            timestamp=now.isoformat(),
            provider=provider,
            model=model,
            role=role,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            cost_usd=usage.cost_usd,
            pricing_available=usage.pricing_available,
            unpriced_tokens=usage.unpriced_tokens,
        )
        self._append_ledger(entry)

    def reconcile_failed(self, reservation: BudgetReservation) -> None:
        """Book a failed/unknown call conservatively at the reserved max."""
        self._reservations.pop(reservation.reservation_id, None)
        now = datetime.fromtimestamp(self._clock(), UTC)
        entry = UsageEntry(
            timestamp=now.isoformat(),
            provider="unknown",
            model="unknown",
            role="unknown",
            input_tokens=0,
            output_tokens=0,
            cost_usd=reservation.max_cost_usd,
            pricing_available=True,
            unpriced_tokens=0,
        )
        self._append_ledger(entry)

    def remaining_today(self) -> float | None:
        if self._limits.daily_usd is None:
            return None
        reserved = sum(r.max_cost_usd for r in self._reservations.values())
        return max(0.0, self._limits.daily_usd - self._spent_today() - reserved)

    def status(self) -> dict[str, Any]:
        return {
            "spent_today_usd": self._spent_today(),
            "spent_month_usd": self._spent_month(),
            "unpriced_tokens_today": self._unpriced_today(),
            "remaining_today_usd": self.remaining_today(),
            "active_reservations": len(self._reservations),
            "daily_limit_usd": self._limits.daily_usd,
            "monthly_limit_usd": self._limits.monthly_usd,
        }
