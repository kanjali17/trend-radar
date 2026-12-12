"""Spend tracking for paid APIs (xAI, X API). Spec section 8: skip paid calls once
month-to-date spend passes MONTHLY_BUDGET_USD, and log every call's cost.

With a ledger, every call's cost is written to job_runs as soon as it is recorded and every
check re-reads month-to-date spend. Without one, a run that was killed (Actions timeout) never
wrote its spend, and two jobs running at once each saw only the spend from before they started:
formal/Budget.tla shows both let spend grow past the cap without bound. With the ledger, TLC finds
spend passes the cap by at most one call per job running at the same time, plus one call per run
killed between the provider billing it and record() (a cost no code can see).
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Protocol

log = logging.getLogger(__name__)


def monthly_budget() -> float:
    return float(os.environ.get("MONTHLY_BUDGET_USD", "85") or 85)


class Ledger(Protocol):
    def add(self, usd: float) -> None: ...
    def month_to_date(self) -> float: ...


class JobRunsLedger:
    """Writes spend to this run's job_runs row on its own autocommit connection, so a write never
    commits (or is rolled back with) the job's own open transaction."""

    def __init__(self, dsn: str, run_id: int, since: datetime):
        import psycopg

        self.conn = psycopg.connect(dsn, autocommit=True, prepare_threshold=None)
        self.run_id, self.since = run_id, since

    def add(self, usd: float) -> None:
        self.conn.execute("update job_runs set cost_usd = coalesce(cost_usd, 0) + %s where id = %s",
                          (usd, self.run_id))

    def month_to_date(self) -> float:
        (total,) = self.conn.execute("select coalesce(sum(cost_usd), 0) from job_runs where started_at >= %s",
                                     (self.since,)).fetchone()
        return float(total)


def open_ledger(run_id: int | None, now: datetime) -> Ledger | None:
    """A ledger for this run when there is a database, else None (dry runs and tests)."""
    dsn = os.environ.get("SUPABASE_DB_URL", "")
    if not dsn or run_id is None:
        return None
    try:
        return JobRunsLedger(dsn, run_id, month_start(now))
    except Exception:
        log.exception("could not open the spend ledger; tracking spend in memory only")
        return None


@dataclass
class Budget:
    """Tracks this run's spend on top of month-to-date spend read from job_runs."""

    month_to_date: float
    limit: float
    run_cap: float | None = None          # optional per-run ceiling
    spent: float = 0.0
    calls: list[tuple[str, float]] = field(default_factory=list)
    ledger: Ledger | None = None
    unwritten: float = 0.0                # recorded spend the ledger failed to store
    _last_read: tuple[float, float] | None = None   # (month total from the db, self.spent at that read)

    def _month_total(self) -> float:
        """Month-to-date spend including this run's. Fresh from the database when there is a ledger."""
        if self.ledger is not None:
            try:
                total = self.ledger.month_to_date() + self.unwritten
                self._last_read = (total, self.spent)
                return total
            except Exception:
                # The last successful read plus what this run spent since. Other jobs' newer spend is
                # unknown here, so this can be low by what they spent since that read.
                log.exception("could not read month-to-date spend; using the last successful read")
                if self._last_read is None:
                    return self.month_to_date + self.spent
                total, spent_then = self._last_read
                return total + (self.spent - spent_then)
        return self.month_to_date + self.spent

    def can_spend(self, estimate: float = 0.0) -> bool:
        total = self._month_total()
        if total + estimate > self.limit:
            log.warning("Monthly budget reached ($%.2f of $%.2f); skipping paid calls", total, self.limit)
            return False
        if self.run_cap is not None and self.spent + estimate > self.run_cap:
            log.warning("Per-run cap reached ($%.2f of $%.2f); skipping paid calls", self.spent, self.run_cap)
            return False
        return True

    def record(self, what: str, usd: float) -> None:
        self.spent += usd
        self.calls.append((what, usd))
        log.info("paid call %s cost $%.4f (run total $%.4f)", what, usd, self.spent)
        if self.ledger is not None and usd:
            try:
                self.ledger.add(usd + self.unwritten)
                self.unwritten = 0.0
            except Exception:
                self.unwritten += usd
                log.exception("could not write spend to job_runs; finish_job will write the run total")


def month_start(now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
