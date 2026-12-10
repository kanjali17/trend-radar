"""LLM topic naming with a fake client: no network."""
import json
from datetime import timedelta

from jobs import llm_naming, run_trends
from jobs.budget import Budget
from jobs.config import Settings
from jobs.embed import HashEmbedder
from jobs.store import MemoryStore
from jobs.tests.conftest import NOW
from jobs.tests.test_pipeline import batch
from jobs.xai import XAIResult


class FakeLLM:
    def __init__(self, replies, enabled=True, cost=0.001):
        self.replies, self.enabled, self.cost = list(replies), enabled, cost
        self.prompts: list[str] = []

    def respond(self, prompt, **kw):
        self.prompts.append(prompt)
        reply = self.replies.pop(0) if self.replies else self.replies_default
        text = reply if isinstance(reply, str) else json.dumps(reply)
        return XAIResult(text, [], self.cost, {})

    replies_default = "not json"


def good(**over):
    base = {"name": "FastThing", "one_liner": "Tiny Rust vector database that runs embedded in your app.",
            "category": "Tools", "relevant": True}
    return {**base, **over}


def seeded_store(monkeypatch):
    store = MemoryStore()
    monkeypatch.setattr(run_trends, "fetch_all", lambda s, only=None: (batch(), {"fake": "ok"}))
    run_trends.run_once(store, Settings(cluster_threshold=0.5), HashEmbedder(), now=NOW)
    return store


def budget():
    return Budget(0.0, 85.0)


def visible(store):
    return {t.slug: t for t in store.topics.values() if t.visible}


# ------------------------------------------------------------------ validation

def test_valid_reply_accepted():
    out = llm_naming.parse_name(good(name="  Fast Thing. "))
    assert out.name == "Fast Thing" and out.category == "Tools" and out.relevant


def test_category_is_normalised_and_checked():
    assert llm_naming.parse_name(good(category="models")).category == "Models"
    for bad in ("Gadgets", ""):
        try:
            llm_naming.parse_name(good(category=bad))
        except ValueError:
            continue
        raise AssertionError("category should be rejected")


def test_name_longer_than_five_words_rejected():
    for bad in ("one two three four five six", ""):
        try:
            llm_naming.parse_name(good(name=bad))
        except ValueError:
            continue
        raise AssertionError("name should be rejected")


def test_one_liner_repeating_name_rejected():
    for text in ("FastThing is a tiny vector database.", "fastthing: tiny vector DB", "FastThing"):
        try:
            llm_naming.parse_name(good(one_liner=text))
        except ValueError:
            continue
        raise AssertionError(f"should reject {text!r}")
    # mentioning the name later in the sentence is fine
    assert llm_naming.parse_name(good(one_liner="A tiny vector database; FastThing runs in-process."))


def test_long_or_cut_off_one_liner_rejected():
    long = "word " * 30
    for text in (long, "Tiny vector database that runs embedded in your app and then…", "x..."):
        try:
            llm_naming.parse_name(good(one_liner=text))
        except ValueError:
            continue
        raise AssertionError(f"should reject {text!r}")
    assert len(llm_naming.parse_name(good(one_liner="a" * 90)).one_liner) == 90


def test_non_object_reply_rejected():
    try:
        llm_naming.parse_name(["nope"])
    except ValueError:
        return
    raise AssertionError


# ------------------------------------------------------------------ run

def test_names_visible_topics_and_marks_them(monkeypatch):
    store = seeded_store(monkeypatch)
    assert set(visible(store)) == {"fastthing", "kestrel-8b"}
    llm = FakeLLM([good(), good(name="Kestrel 8B", category="Models",
                                one_liner="Open-weights 8B language model from Org.")])
    res = llm_naming.run(store, llm, budget(), NOW)
    assert res["named"] == 2 and res["calls"] == 2 and res["failed"] == 0
    names = {t.name: t for t in visible(store).values()}
    assert set(names) == {"FastThing", "Kestrel 8B"}
    assert all(t.llm_named for t in names.values())
    # slugs stay stable so existing links and follows keep working
    assert set(visible(store)) == {"fastthing", "kestrel-8b"}
    # the rule-generated name was passed as a hint and the items were listed
    assert "fastthing" in llm.prompts[0] and "[hn]" in llm.prompts[0]


def test_llm_named_topics_are_not_renamed_next_run(monkeypatch):
    store = seeded_store(monkeypatch)
    llm_naming.run(store, FakeLLM([good(), good(name="Kestrel 8B", category="Models",
                                                  one_liner="Open-weights 8B language model.")]), budget(), NOW)
    llm2 = FakeLLM([])
    res = llm_naming.run(store, llm2, budget(), NOW + timedelta(hours=3))
    assert res["calls"] == 0 and llm2.prompts == []
    # and the trends pipeline does not overwrite the LLM name on a re-run
    monkeypatch.setattr(run_trends, "fetch_all", lambda s, only=None: (batch(), {"fake": "ok"}))
    run_trends.run_once(store, Settings(cluster_threshold=0.5), HashEmbedder(), now=NOW + timedelta(hours=3))
    assert {t.name for t in visible(store).values()} == {"FastThing", "Kestrel 8B"}


def test_invalid_then_valid_retries_once(monkeypatch):
    store = seeded_store(monkeypatch)
    llm = FakeLLM(["oops not json", good()])
    res = llm_naming.run(store, llm, budget(), NOW, cap=2)
    assert res["named"] == 1 and res["calls"] == 2
    assert "rejected" in llm.prompts[1]


def test_invalid_twice_falls_back_to_rules(monkeypatch):
    store = seeded_store(monkeypatch)
    before = {t.slug: (t.name, t.one_liner, t.category) for t in visible(store).values()}
    res = llm_naming.run(store, FakeLLM(["nope", "still nope"] * 2), budget(), NOW)
    assert res["named"] == 0 and res["failed"] == 2 and res["calls"] == 4
    assert {t.slug: (t.name, t.one_liner, t.category) for t in visible(store).values()} == before
    assert not any(t.llm_named for t in visible(store).values())
    # after MAX_TRIES failures a topic is left alone
    llm_naming.run(store, FakeLLM(["nope"] * 4), budget(), NOW)
    llm3 = FakeLLM([])
    assert llm_naming.run(store, llm3, budget(), NOW)["calls"] == 0


def test_one_liner_repeating_name_triggers_retry(monkeypatch):
    store = seeded_store(monkeypatch)
    llm = FakeLLM([good(one_liner="FastThing is a vector database."), good()])
    res = llm_naming.run(store, llm, budget(), NOW, cap=2)
    assert res["named"] == 1 and "start with or repeat the name" in llm.prompts[1]


def test_cap_counts_calls_including_retries(monkeypatch):
    store = seeded_store(monkeypatch)
    llm = FakeLLM(["bad", "bad", good()])
    res = llm_naming.run(store, llm, budget(), NOW, cap=3)
    assert res["calls"] == 3 and len(llm.prompts) == 3
    assert res["failed"] == 1 and res["named"] == 1
    llm = FakeLLM([good()] * 5)
    store2 = seeded_store(monkeypatch)
    assert llm_naming.run(store2, llm, budget(), NOW, cap=1)["calls"] == 1
    assert len(llm.prompts) == 1


def test_irrelevant_topic_is_hidden(monkeypatch):
    store = seeded_store(monkeypatch)
    res = llm_naming.run(store, FakeLLM([good(relevant=False)]), budget(), NOW, cap=1)
    assert res["hidden"] == 1
    assert sum(t.hidden for t in store.topics.values()) == 1
    assert sum(1 for t in store.topics.values() if t.visible and not t.hidden) == 1
    # a hidden topic is never offered to the LLM again
    assert all(not t.hidden for *_, t in [(p[0], store.topics[p[0]]) for p in llm_naming.pending(store, 10)])


def test_no_key_keeps_rule_names(monkeypatch):
    store = seeded_store(monkeypatch)
    before = {t.slug: t.name for t in store.topics.values()}
    for llm in (None, FakeLLM([good()], enabled=False)):
        res = llm_naming.run(store, llm, budget(), NOW)
        assert res["skipped"] and res["calls"] == 0
    assert {t.slug: t.name for t in store.topics.values()} == before
    assert llm_naming.run(store, FakeLLM([good()], enabled=False), budget(), NOW)["named"] == 0


def test_run_once_without_llm_is_rule_based(monkeypatch):
    store = seeded_store(monkeypatch)
    assert {t.name for t in visible(store).values()} == {"fastthing", "Kestrel-8B"}


def test_run_once_logs_cost_and_names(monkeypatch):
    store = MemoryStore()
    monkeypatch.setattr(run_trends, "fetch_all", lambda s, only=None: (batch(), {"fake": "ok"}))
    llm = FakeLLM([good(), good(name="Kestrel 8B", category="Models", one_liner="Open-weights 8B model.")],
                  cost=0.002)
    r = run_trends.run_once(store, Settings(cluster_threshold=0.5), HashEmbedder(), now=NOW, llm=llm)
    assert r["naming"]["named"] == 2
    assert store.job_runs[0]["cost_usd"] == 0.004


def test_budget_exhausted_skips_calls(monkeypatch):
    store = seeded_store(monkeypatch)
    llm = FakeLLM([good()])
    res = llm_naming.run(store, llm, Budget(85.0, 85.0), NOW)
    assert res["calls"] == 0 and llm.prompts == [] and res["failed"] == 0


def test_llm_exception_does_not_raise(monkeypatch):
    store = seeded_store(monkeypatch)

    class Boom(FakeLLM):
        def respond(self, *a, **k):
            raise RuntimeError("LLM rate-limited after retries")

    res = llm_naming.run(store, Boom([]), budget(), NOW)
    assert res["named"] == 0 and res["calls"] == 1    # a rate limit stops the pass at once
    assert not any(t.llm_named for t in store.topics.values())
