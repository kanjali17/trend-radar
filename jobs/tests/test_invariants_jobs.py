"""Job invariants (docs/invariants.md, X1): the paid X breakout search runs at most once per listed
hour per UTC day, whatever the run times, retries and duplicate dispatches."""
from datetime import datetime, timedelta, timezone

from hypothesis import given, settings, strategies as st

from jobs import run_breakouts

DAY0 = datetime(2026, 12, 12, tzinfo=timezone.utc)


@settings(max_examples=500, deadline=None)
@given(st.sets(st.integers(0, 23), min_size=1, max_size=4),
       st.lists(st.integers(0, 3 * 24 * 60 - 1), min_size=1, max_size=120),
       st.one_of(st.just([True] * 120), st.lists(st.booleans(), min_size=120, max_size=120)))
def test_x_fetch_at_most_once_per_slot(hours, minutes, stores):
    """Runs at any minutes over 3 days (hourly cron, pg_cron dispatches, retries). A fetch that stores
    posts advances max(items.fetched_at); one that stores none (0 posts read, $0) does not."""
    import os
    saved = {k: os.environ.get(k) for k in ("X_BREAKOUTS", "X_BREAKOUT_HOURS")}
    os.environ["X_BREAKOUTS"] = "daily"
    os.environ["X_BREAKOUT_HOURS"] = ",".join(map(str, sorted(hours)))
    try:
        _check(hours, minutes, stores)
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _check(hours, minutes, stores):
    last = None
    paid: dict[tuple, int] = {}
    for n, m in enumerate(sorted(minutes)):
        now = DAY0 + timedelta(minutes=m)
        if run_breakouts.x_due(now, last) and stores[n % len(stores)]:
            slot = max(h for h in hours if h <= now.hour)
            key = (now.date(), slot)
            paid[key] = paid.get(key, 0) + 1
            last = now
    assert all(v == 1 for v in paid.values()), paid
    for (day, slot) in paid:
        assert slot in hours
    if all(stores):
        # liveness: every slot that had a run inside its window got its one search
        for m in minutes:
            now = DAY0 + timedelta(minutes=m)
            passed = [h for h in hours if h <= now.hour]
            if passed:
                assert (now.date(), max(passed)) in paid, (now, paid)
