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
    from jobs import fetchers

    def boom(settings):
        raise RuntimeError("down")

    monkeypatch.setattr(run_trends, "FETCHERS", {"hn": boom, "github": lambda s: batch()[:2]})
    store = MemoryStore()
    out = run_trends.run_once(store, Settings(), HashEmbedder(), now=NOW)
    assert out["status"]["hn"].startswith("FAILED")
    assert store.job_runs[0]["ok"] is True and "hn" in store.job_runs[0]["error"]
