"""Spend tracking for paid APIs (xAI, X API). Spec section 8: skip paid calls once
month-to-date spend passes MONTHLY_BUDGET_USD, and log every call's cost."""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone

log = logging.getLogger(__name__)


def monthly_budget() -> float:
    return float(os.environ.get("MONTHLY_BUDGET_USD", "85") or 85)


@dataclass
class Budget:
    """Tracks this run's spend on top of month-to-date spend read from job_runs."""

    month_to_date: float
    limit: float
    run_cap: float | None = None          # optional per-run ceiling
    spent: float = 0.0
    calls: list[tuple[str, float]] = field(default_factory=list)

    def can_spend(self, estimate: float = 0.0) -> bool:
        if self.month_to_date + self.spent + estimate > self.limit:
            log.warning("Monthly budget reached ($%.2f of $%.2f); skipping paid calls",
                        self.month_to_date + self.spent, self.limit)
            return False
        if self.run_cap is not None and self.spent + estimate > self.run_cap:
            log.warning("Per-run cap reached ($%.2f of $%.2f); skipping paid calls", self.spent, self.run_cap)
            return False
        return True

    def record(self, what: str, usd: float) -> None:
        self.spent += usd
        self.calls.append((what, usd))
        log.info("paid call %s cost $%.4f (run total $%.4f)", what, usd, self.spent)


def month_start(now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
