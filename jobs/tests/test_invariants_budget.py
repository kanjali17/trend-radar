"""Spend-cap invariants (docs/invariants.md, B1-B3). The concurrency/crash argument is model-checked in
formal/Budget.tla; these tests pin the code to the model's "new" mode."""
from hypothesis import given, settings, strategies as st

from jobs.budget import Budget


class SharedDB:
    """job_runs: one cost per run id."""

    def __init__(self):
        self.costs: dict[int, float] = {}


class FakeLedger:
    def __init__(self, db: SharedDB, run_id: int, fail_writes: bool = False):
        self.db, self.run_id, self.fail = db, run_id, fail_writes
        db.costs.setdefault(run_id, 0.0)

    def add(self, usd):
        if self.fail:
            raise RuntimeError("db down")
        self.db.costs[self.run_id] += usd

    def month_to_date(self):
        return sum(self.db.costs.values())


def test_counterexample_concurrent_runs_without_ledger():
    """Two runs that start together each see $0 spent and each spend up to the limit."""
    a, b = Budget(0.0, 1.0), Budget(0.0, 1.0)
    billed = 0.0
    for _ in range(10):
        for bud in (a, b):
            if bud.can_spend(0.1):
                bud.record("call", 0.1)
                billed += 0.1
    assert billed > 1.5          # the old design: nearly twice the cap


def test_concurrent_runs_with_ledger_share_the_cap():
    db = SharedDB()
    a, b = Budget(0.0, 1.0, ledger=FakeLedger(db, 1)), Budget(0.0, 1.0, ledger=FakeLedger(db, 2))
    billed = 0.0
    for _ in range(10):
        for bud in (a, b):
            if bud.can_spend(0.1):
                bud.record("call", 0.1)
                billed += 0.1
    assert billed <= 1.0 + 1e-9


def test_crashed_run_spend_is_already_stored():
    db = SharedDB()
    a = Budget(0.0, 1.0, ledger=FakeLedger(db, 1))
    a.record("call", 0.7)            # then the runner is killed: no finish_job
    b = Budget(0.0, 1.0, ledger=FakeLedger(db, 2))
    assert not b.can_spend(0.4)


def test_failed_ledger_write_still_counts():
    db = SharedDB()
    bud = Budget(0.0, 1.0, ledger=FakeLedger(db, 1, fail_writes=True))
    bud.record("call", 0.9)
    assert not bud.can_spend(0.2)
    bud.ledger.fail = False
    bud.record("call", 0.05)
    assert abs(db.costs[1] - 0.95) < 1e-9 and bud.unwritten == 0


@settings(max_examples=300, deadline=None)
@given(st.lists(st.tuples(st.integers(0, 2), st.integers(1, 40), st.integers(0, 40)), max_size=60),
       st.integers(10, 200))
def test_overspend_at_most_one_call_per_job(steps, limit_cents):
    """B2, sequential interleavings of 3 jobs: billed <= limit + one call's overrun beyond its estimate."""
    db = SharedDB()
    jobs = [Budget(0.0, limit_cents / 100, ledger=FakeLedger(db, j)) for j in range(3)]
    billed, worst_overrun = 0.0, 0.0
    for j, est, extra in steps:
        if jobs[j].can_spend(est / 100):
            cost = (est + extra) / 100          # real cost can exceed the estimate
            jobs[j].record("call", cost)
            billed += cost
            worst_overrun = max(worst_overrun, cost)
    assert billed <= limit_cents / 100 + worst_overrun + 1e-9
    assert abs(sum(db.costs.values()) - billed) < 1e-9        # the ledger matches what was billed


@given(st.floats(0, 100), st.floats(0, 100), st.floats(0, 10))
def test_no_call_starts_past_the_cap(mtd, limit, estimate):
    """B1: can_spend never approves a call that would start past the cap."""
    bud = Budget(mtd, limit)
    if bud.can_spend(estimate):
        assert mtd + estimate <= limit


def test_db_read_failure_uses_last_successful_read_not_the_start_snapshot():
    """Review counterexample: the fallback was the start-of-run snapshot, so other jobs' spend vanished."""
    db = SharedDB()
    db.costs[9] = 0.0
    bud = Budget(0.0, 1.0, ledger=FakeLedger(db, 1))
    db.costs[9] = 0.95                      # another job spends after this run started
    assert not bud.can_spend(0.5)           # a successful read sees it
    bud.ledger.month_to_date = lambda: (_ for _ in ()).throw(RuntimeError("db down"))
    assert not bud.can_spend(0.5)           # still blocked from the last successful read
