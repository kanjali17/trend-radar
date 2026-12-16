"""Integration test for PostgresStore. Runs only when TEST_DATABASE_URL is set (CI sets it)."""
import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import pytest

from jobs import run_trends
from jobs.config import Settings
from jobs.embed import HashEmbedder
from jobs.replay import load_raw
from jobs.tests.conftest import NOW

DSN = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def store():
    import psycopg

    env = {**os.environ, "SUPABASE_DB_URL": DSN}
    with psycopg.connect(DSN, autocommit=True) as conn:
        for role in ("anon", "authenticated"):
            conn.execute(f"do $$ begin create role {role} nologin; exception when duplicate_object then null; end $$")
    subprocess.run([sys.executable, str(ROOT / "scripts" / "migrate.py")], check=True, env=env)
    with psycopg.connect(DSN, autocommit=True) as conn:
        conn.execute("truncate items, topics, topic_items, snapshots, job_runs restart identity cascade")
    from jobs.store import PostgresStore

    return PostgresStore(DSN)


def test_rerun_creates_no_duplicates(store, monkeypatch):
    items = load_raw(Path(__file__).parent / "fixtures")
    monkeypatch.setattr(run_trends, "fetch_all", lambda s, only=None: (items, {"replay": "ok"}))
    settings = Settings(cluster_threshold=0.5)
    first = run_trends.run_once(store, settings, HashEmbedder(), now=NOW)
    second = run_trends.run_once(store, settings, HashEmbedder(), now=NOW + timedelta(hours=3))
    assert first["new_topics"] > 0 and second["new_topics"] == 0
    with store.conn.cursor() as cur:
        cur.execute("select count(*), count(distinct slug) from topics")
        n_topics, n_slugs = cur.fetchone()
        cur.execute("select count(*), count(distinct item_id) from topic_items")
        links, linked = cur.fetchone()
        cur.execute("select count(*) from items")
        (n_items,) = cur.fetchone()
        cur.execute("select count(*) from snapshots")
        (snaps,) = cur.fetchone()
    store.conn.rollback()
    assert n_topics == n_slugs == first["new_topics"]
    assert n_items == len(items) and links == linked == n_items
    assert snaps == 2 * n_topics


def test_quiet_topic_decays_and_returning_story_rejoins(store, monkeypatch):
    from jobs.tests.conftest import mk
    from jobs.tests.test_pipeline import batch, run

    run(store, monkeypatch, batch(), NOW)
    later = NOW + timedelta(days=10)
    back = [mk("hn", "301", "FastThing 2.0: tiny vector database gets faster",
               body="https://github.com/acme/fastthing/releases/tag/v2", score=400, hours_ago=-238)]
    assert run(store, monkeypatch, back, later)["new_topics"] == 0
    with store.conn.cursor() as cur:
        cur.execute("select t.slug from topic_items ti join topics t on t.id = ti.topic_id "
                    "join items i on i.id = ti.item_id where i.external_id = '301'")
        assert cur.fetchone() == ("fastthing",)
        cur.execute("select heat_score, status, (select count(*) from snapshots s where s.topic_id = t.id) "
                    "from topics t where slug = 'kestrel-8b'")
        assert cur.fetchone() == (0.0, "fading", 2)
    store.conn.rollback()


def test_velocity_baseline_with_ten_minute_runs(store, monkeypatch):
    from jobs.tests.test_velocity_baseline import check_ten_minute_runs

    check_ten_minute_runs(store, monkeypatch)


def test_started_within_counts_failed_runs_in_the_window(store):
    run_id = store.start_job("explain", NOW)
    store.finish_job(run_id, False, 0, "boom", 0)
    assert store.started_within("explain", NOW + timedelta(minutes=10), timedelta(minutes=55))
    assert not store.started_within("explain", NOW + timedelta(minutes=56), timedelta(minutes=55))
    assert not store.started_within("signal", NOW + timedelta(minutes=10), timedelta(minutes=55))


def test_duplicate_launch_topics_merge_in_postgres(store, monkeypatch):
    from jobs import links
    from jobs.tests.test_pipeline import run
    from jobs.tests.test_product_merge import POST_A, POST_B, lyria

    real = links.product_key
    monkeypatch.setattr(links, "product_key", lambda item: None)   # split, as before the fix
    run(store, monkeypatch, [lyria(*POST_A)], NOW)
    run(store, monkeypatch, [lyria(*POST_B)], NOW + timedelta(minutes=10))
    monkeypatch.setattr(links, "product_key", real)
    run(store, monkeypatch, [lyria(*POST_A)], NOW + timedelta(minutes=20))
    with store.conn.cursor() as cur:
        cur.execute("select id, hidden from topics order by id")
        (keep, keep_hidden), (drop, drop_hidden) = cur.fetchall()
        cur.execute("select topic_id, count(*) from topic_items group by topic_id")
        assert cur.fetchall() == [(keep, 2)]
    store.conn.rollback()
    assert drop_hidden and not keep_hidden
