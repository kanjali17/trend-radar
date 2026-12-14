"""Velocity is measured against the heat from about 3 hours ago, however often the trends job runs."""
from datetime import timedelta

from jobs.store import MemoryStore, baseline_heat
from jobs.tests.conftest import NOW
from jobs.tests.test_pipeline import batch, run


def test_baseline_is_latest_snapshot_at_least_three_hours_old():
    snaps = [(NOW - timedelta(hours=5), 10.0), (NOW - timedelta(hours=3), 20.0), (NOW - timedelta(minutes=10), 60.0)]
    assert baseline_heat(snaps, NOW) == 20.0


def test_young_topic_compares_with_its_first_snapshot():
    snaps = [(NOW - timedelta(minutes=10), 60.0), (NOW - timedelta(minutes=40), 30.0)]
    assert baseline_heat(snaps, NOW) == 30.0
    assert baseline_heat([], NOW) is None


def add_snapshots(store, tid, snaps):
    """Add (taken_at, heat) snapshots to either store."""
    if isinstance(store, MemoryStore):
        store.snapshots += [(tid, at, heat) for at, heat in snaps]
        return
    with store.conn.cursor() as cur:
        cur.executemany("insert into snapshots (topic_id, taken_at, heat_score) values (%s, %s, %s)",
                        [(tid, at, heat) for at, heat in snaps])
    store.conn.commit()


def check_ten_minute_runs(store, monkeypatch):
    run(store, monkeypatch, batch(), NOW)
    tid = next(iter(store.load_state(NOW, 7).prev_heat))
    add_snapshots(store, tid, [(NOW - timedelta(hours=4), 7.0), (NOW - timedelta(hours=1), 55.0)])
    # Ten minutes later: the 4-hour-old snapshot is the only one at least 3 hours old.
    assert store.load_state(NOW + timedelta(minutes=10), 7).prev_heat[tid] == 7.0


def test_memory_store_ten_minute_runs(monkeypatch):
    check_ten_minute_runs(MemoryStore(), monkeypatch)

