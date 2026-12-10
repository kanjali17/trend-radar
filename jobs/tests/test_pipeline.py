"""End to end with an in-memory store: multi-source topics form, re-runs don't duplicate."""
from datetime import timedelta

from jobs import run_trends
from jobs.config import Settings
from jobs.embed import HashEmbedder
from jobs.store import MemoryStore
from jobs.tests.conftest import NOW, mk


def batch():
    return [
        mk("github", "acme/fastthing", "acme/fastthing", body="FastThing tiny vector database rust", stars=900),
        mk("hn", "101", "Show HN: FastThing, a tiny vector database",
           body="https://github.com/acme/fastthing", score=300, comments=80),
        mk("reddit", "t3_a", "FastThing tiny vector database benchmark results", score=200, comments=40),
        mk("hf", "model:Org/Kestrel-8B", "Org/Kestrel-8B", body="text-generation", score=120, likes=400),
        mk("reddit", "t3_b", "Kestrel-8B weights released",
           body="https://huggingface.co/Org/Kestrel-8B", score=500, comments=90),
        mk("hn", "102", "Unrelated story about gardening robots", score=50, comments=4),
    ]


def run(store, monkeypatch, items, now):
    monkeypatch.setattr(run_trends, "fetch_all", lambda s, only=None: (items, {"fake": "ok"}))
    return run_trends.run_once(store, Settings(cluster_threshold=0.5), HashEmbedder(), now=now)


def test_multi_source_topics_and_rerun_idempotent(monkeypatch):
    store = MemoryStore()
    r1 = run(store, monkeypatch, batch(), NOW)
    visible = {t.name: t for t in store.topics.values() if t.visible}
    assert set(visible) == {"fastthing", "Kestrel-8B"}
    assert visible["fastthing"].source_count == 3
    assert visible["Kestrel-8B"].category == "Models"
    assert all(0 <= t.heat_score <= 100 for t in store.topics.values())
    n_topics, n_items, n_links = len(store.topics), len(store.items), len(store.topic_items)

    r2 = run(store, monkeypatch, batch(), NOW + timedelta(hours=3))
    assert r2["new_topics"] == 0
    assert (len(store.topics), len(store.items), len(store.topic_items)) == (n_topics, n_items, n_links)
    assert len({t.slug for t in store.topics.values()}) == len(store.topics)
    # one snapshot per topic per run
    assert len(store.snapshots) == 2 * n_topics
    assert r1["new_topics"] == n_topics


def test_new_item_joins_existing_topic(monkeypatch):
    store = MemoryStore()
    run(store, monkeypatch, batch(), NOW)
    later = batch() + [mk("hn", "103", "FastThing 1.0 released",
                          body="https://github.com/acme/fastthing/releases", score=90)]
    r = run(store, monkeypatch, later, NOW + timedelta(hours=3))
    assert r["new_topics"] == 0
    fast = next(t for t in store.topics.values() if t.name == "fastthing")
    member_ids = {iid for tid, iid in store.topic_items if tid == fast.id}
    assert store.by_key[("hn", "103")] in member_ids


def test_one_failed_fetcher_does_not_stop_the_run(monkeypatch):

    def boom(settings):
        raise RuntimeError("down")

    monkeypatch.setattr(run_trends, "FETCHERS", {"hn": boom, "github": lambda s: batch()[:2]})
    store = MemoryStore()
    out = run_trends.run_once(store, Settings(), HashEmbedder(), now=NOW)
    assert out["status"]["hn"].startswith("FAILED")
    assert store.job_runs[0]["ok"] is True and "hn" in store.job_runs[0]["error"]


def _snapshots(store, tid):
    return [s for s in store.snapshots if s[0] == tid]


def test_topic_that_went_quiet_decays_once(monkeypatch):
    store = MemoryStore()
    run(store, monkeypatch, batch(), NOW)
    fast = next(t for t in store.topics.values() if t.name == "fastthing")
    assert fast.heat_score > 5
    later = NOW + timedelta(days=10)
    run(store, monkeypatch, [mk("hn", "900", "Gardening robots part 2", score=40, hours_ago=-240)], later)
    fast = store.topics[fast.id]
    assert (fast.heat_score, fast.status) == (0.0, "fading")
    assert _snapshots(store, fast.id)[-1] == (fast.id, later, 0.0)
    n = len(_snapshots(store, fast.id))
    run(store, monkeypatch, [mk("hn", "901", "Gardening robots part 3", score=40, hours_ago=-243)],
        later + timedelta(hours=3))
    assert len(_snapshots(store, fast.id)) == n          # already at 0: no new snapshot every run


def test_returning_story_rejoins_its_topic(monkeypatch):
    store = MemoryStore()
    run(store, monkeypatch, batch(), NOW)
    back = [mk("hn", "301", "FastThing 2.0: tiny vector database gets faster",
               body="https://github.com/acme/fastthing/releases/tag/v2", score=400, comments=90, hours_ago=-238)]
    r = run(store, monkeypatch, back, NOW + timedelta(days=10))
    assert r["new_topics"] == 0
    fast = next(t for t in store.topics.values() if t.name == "fastthing")
    assert (fast.id, store.by_key[("hn", "301")]) in store.topic_items
    assert fast.heat_score > 0


def test_topics_older_than_lookback_are_not_loaded(monkeypatch):
    from jobs.store import TOPIC_LOOKBACK_DAYS
    store = MemoryStore()
    run(store, monkeypatch, batch(), NOW)
    state = store.load_state(NOW + timedelta(days=TOPIC_LOOKBACK_DAYS + 1), 8)
    assert not state.topics and not state.past_items
