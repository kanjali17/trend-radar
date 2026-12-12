"""The job_runs ledger on Postgres: spend is stored per call and seen by other runs at once."""
from datetime import datetime, timezone

import pytest

from jobs.budget import Budget, JobRunsLedger
from jobs.tests.test_postgres_store import DSN, store  # noqa

pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")
NOW = datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc)


def test_spend_survives_a_killed_run_and_reaches_a_concurrent_one(store):  # noqa: F811
    a_id, b_id = store.start_job("breakouts", NOW), store.start_job("signal", NOW)
    a = Budget(store.month_to_date_cost(NOW.replace(day=1)), 1.0, ledger=JobRunsLedger(DSN, a_id, NOW.replace(day=1)))
    b = Budget(store.month_to_date_cost(NOW.replace(day=1)), 1.0, ledger=JobRunsLedger(DSN, b_id, NOW.replace(day=1)))
    assert a.can_spend(0.6)
    a.record("x_api_search", 0.6)                 # a is killed here: finish_job never runs
    assert store.month_to_date_cost(NOW.replace(day=1)) == pytest.approx(0.6)
    assert not b.can_spend(0.5)                   # b started before a spent, and still sees it
    assert b.can_spend(0.4)
    b.record("x_signal", 0.4)
    store.finish_job(b_id, True, 0, None, b.spent)
    assert store.month_to_date_cost(NOW.replace(day=1)) == pytest.approx(1.0)
    assert not a.can_spend(0.01)
