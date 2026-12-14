"""Bug-regression properties: heat, the trends pipeline, explainer runs and LLM fallbacks.

Each test fails on the code just before the named fix and passes now.
"""
import importlib
import json
from datetime import timedelta

import httpx
import numpy as np
import pytest
from hypothesis import assume, example, given, settings
from hypothesis import strategies as st

from jobs import score
from jobs.tests.conftest import NOW, mk

# Modules are imported lazily so each test also runs against older trees that lack some of them.

H = timedelta(hours=1)


def _m(name):
    return importlib.import_module(f"jobs.{name}")


def _heat(items):
    return score.topic_heat(items, score.normalized_engagement(items), NOW).heat_raw


PAPER_ITEM = st.builds(
    lambda n, likes, hrs: (n, likes, hrs),
    st.integers(1000, 9999), st.integers(0, 500), st.integers(0, 150))


@given(st.lists(PAPER_ITEM, min_size=2, max_size=6, unique_by=lambda p: p[0]), st.data())
def test_arxiv_and_hf_papers_are_one_source_family(papers, data):
    """b2a1ba4: arXiv and HF daily papers list the same papers but earned the 1.25x multi-source
    bonus, so a paper on both feeds outranked a real cross-community trend."""
    def as_hf(n, likes, hrs):
        return mk("hf", f"paper:2612.{n}", f"Paper {n}", likes=likes, hours_ago=hrs)

    def as_arxiv(n, likes, hrs):
        return mk("arxiv", f"2612.{n}", f"Paper {n}", hours_ago=hrs)

    split = data.draw(st.integers(1, len(papers) - 1))
    mixed = [as_arxiv(*p) for p in papers[:split]] + [as_hf(*p) for p in papers[split:]]
    # The same papers as one feed (arXiv carries no engagement numbers, so weigh it alike).
    norm = score.normalized_engagement(mixed)
    one_feed = [as_arxiv(*p) for p in papers]
    norm_one = {it.key: norm[m.key] for it, m in zip(one_feed, mixed)}
    mixed_heat = score.topic_heat(mixed, norm, NOW).heat_raw
    one_heat = score.topic_heat(one_feed, norm_one, NOW).heat_raw
    assert mixed_heat == pytest.approx(one_heat)


ENGAGED = st.builds(lambda n, s, c, h: mk("hn", f"h{n}", f"Story {n}", score=s, comments=c, hours_ago=h),
                    st.integers(0, 10**6), st.integers(1, 2000), st.integers(0, 500), st.integers(1, 23))


@given(st.lists(ENGAGED, min_size=1, max_size=5, unique_by=lambda it: it.key), st.integers(25, 190))
@example([mk("hn", "h1", "Story", score=300, comments=80, hours_ago=2)], 72)
def test_older_topic_ranks_below_fresh_one_with_same_activity(recent, first_post_hours_ago):
    """b2a1ba4: heat had no time decay, so a topic first seen days ago with steady engagement tied a fresh one."""
    old_post = mk("hn", "first", "Story first", score=0, comments=0, hours_ago=first_post_hours_ago)
    fresh, older = recent, recent + [old_post]
    norm = score.normalized_engagement(older)
    norm[old_post.key] = 0.0          # the old post adds no engagement, only age
    assert score.topic_heat(older, norm, NOW).heat_raw < score.topic_heat(fresh, norm, NOW).heat_raw


@given(st.floats(0, 100, allow_nan=False))
@example(0.0)
def test_new_topic_status_follows_the_bands(heat):
    """b2a1ba4: a brand-new topic was always "rising", even at heat 0."""
    assert score.velocity_and_status(heat, None) == score.velocity_and_status(heat, 0.0)


@given(st.integers(1, 5000), st.integers(9, 900), st.integers(0, 20))
@example(900, 400, 1)
def test_decay_age_uses_activity_time_for_trending_repos(stars, posted_days_ago, seen_hours_ago):
    """07ee695: decay age used posted_at, so a repo created long ago but trending today was
    decayed as if it were 8 days old. Repos and HF models are active while we keep seeing them."""
    seen = NOW - seen_hours_ago * H

    def repo(posted_days):
        return mk("github", "acme/old", "acme/old", stars=stars, hours_ago=24 * posted_days, fetched_at=seen)

    assert _heat([repo(posted_days_ago)]) == pytest.approx(_heat([repo(0)]))


# ------------------------------------------------------------------ pipeline (in-memory store)

def _batch():
    from jobs.tests.test_pipeline import batch
    return batch()


def _run(st_, items, now):
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(_m("run_trends"), "fetch_all", lambda s, only=None: (items, {"fake": "ok"}))
        settings_ = _m("config").Settings(cluster_threshold=0.5)
        return _m("run_trends").run_once(st_, settings_, _m("embed").HashEmbedder(), now=now)


@settings(max_examples=15)
@given(st.floats(8.5, 59.0))
@example(10.0)
def test_topics_that_went_quiet_lose_their_heat(gap_days):
    """bd1c8f6: a topic whose items all aged out of the window was never rescored and kept heat 100 / "rising"."""
    s = _m("store").MemoryStore()
    _run(s, _batch(), NOW)
    later = NOW + timedelta(days=gap_days)
    _run(s, [mk("hn", "900", "Gardening robots part 2", score=40, hours_ago=-24 * gap_days)], later)
    in_window = {tid for tid, iid in s.topic_items
                 if (s.items[iid].posted_at or later) >= later - timedelta(days=8)}
    for t in s.topics.values():
        if t.id not in in_window:
            assert t.heat_score == 0 and t.status != "rising", (t.name, t.heat_score, t.status)


@settings(max_examples=15)
@given(st.floats(9.0, 59.0), st.sampled_from(["2.0", "returns", "gets faster", "benchmarks", "v3"]))
@example(10.0, "2.0")
def test_returning_story_rejoins_its_topic(gap_days, words):
    """bd1c8f6: a story back after 10 days (new posts linking the same repo) became a duplicate topic."""
    s = _m("store").MemoryStore()
    _run(s, _batch(), NOW)
    back = [mk("hn", "301", f"FastThing {words}", body="https://github.com/acme/fastthing/releases",
               score=400, comments=90, hours_ago=-24 * gap_days + 2)]
    r = _run(s, back, NOW + timedelta(days=gap_days))
    assert r["new_topics"] == 0
    fast = next(t for t in s.topics.values() if t.name == "fastthing")
    assert (fast.id, s.by_key[("hn", "301")]) in s.topic_items


# ------------------------------------------------------------------ explainer job outcome

class _FakeStore:
    last = None

    def __init__(self, dsn):
        self.conn = None

    def started_within(self, job, now, window):
        return False

    def start_job(self, job, now):
        return 1

    def month_to_date_cost(self, since):
        return 0.0

    def finish_job(self, run_id, ok, items_fetched, error, cost_usd=0.0):
        _FakeStore.last = ok


def _main_with(result):
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("SUPABASE_DB_URL", "postgresql://unused")
        mp.setattr(_m("run_explain"), "PostgresStore", _FakeStore)
        mp.setattr(_m("run_explain"), "pick_llm", lambda: _m("llm").ChatLLM(api_key="k"))
        mp.setattr(_m("explain"), "run", lambda *a, **k: {"cost_usd": 0, **result})
        code = _m("run_explain").main()
    return code, _FakeStore.last


SLUGS = st.lists(st.from_regex(r"[a-z]{3,8}", fullmatch=True), max_size=4, unique=True)


@given(SLUGS, st.lists(st.sampled_from(["LLM 400: bad key", "no valid explainer JSON", "KeyError: 'x'"]),
                       max_size=4))
@example([], ["LLM 400: bad key", "LLM 400: bad key"])
def test_explain_job_fails_when_every_topic_failed(explained, errors):
    """0cfb0f0: a run where every topic hit e.g. an invalid key was logged ok and exited 0."""
    failed = [f"t{i}: {e}" for i, e in enumerate(errors)]
    code, ok = _main_with({"explained": explained, "failed": failed})
    expected = bool(explained) or not failed
    assert ok is expected and code == (0 if expected else 1)


@given(st.integers(1, 6))
@example(1)
def test_explain_job_stays_ok_when_the_llm_is_only_rate_limited(n_failed):
    """aa0d1ce: a free-tier outage (rate-limited on every topic) turned the job red."""
    failed = [f"t{i}: LLM rate-limited after retries" for i in range(n_failed)]
    assert _main_with({"explained": [], "failed": failed}) == (0, True)


class _Conn:
    def rollback(self):
        pass

    def commit(self):
        pass


class _Budget:
    spent = 0.0

    def can_spend(self, usd):
        return True


@given(st.integers(1, 8).flatmap(lambda n: st.tuples(st.just(n), st.integers(0, n - 1))))
@example((10, 0))
def test_explainers_stop_at_the_first_rate_limit(case):
    """aa0d1ce: a 503 outage made every one of 10 topics wait ~3 min before failing, stalling the job for 20 min."""
    n_topics, first_limited = case
    calls = []

    def fake_generate(xai, budget, topic, sources):
        calls.append(topic["slug"])
        if len(calls) - 1 >= first_limited:
            raise RuntimeError("LLM rate-limited after retries")
        # returning None means "no valid explainer JSON": a per-topic failure, so the run keeps going

    topics = [{"id": i, "slug": f"t{i}", "name": f"T{i}"} for i in range(n_topics)]
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(_m("explain"), "pick_topics", lambda conn, now: topics)
        mp.setattr(_m("explain"), "topic_items", lambda conn, tid: [])
        mp.setattr(_m("explain"), "community_takes", lambda client, items: [])
        mp.setattr(_m("explain"), "generate", fake_generate)
        _m("explain").run(_Conn(), _m("llm").ChatLLM(api_key="k"), _Budget(), now=NOW)
    assert len(calls) == first_limited + 1


@given(st.integers(1, 8))
@example(5)
def test_topic_naming_stops_at_the_first_rate_limit(n_topics):
    """aa0d1ce: LLM naming kept calling after a rate limit and ate the explainers' free quota."""
    calls = []

    def fake_name_one(*a, **k):
        calls.append(1)
        raise RuntimeError("LLM rate-limited after retries")

    pending = [(i, f"t{i}", f"T{i}", []) for i in range(n_topics)]
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(_m("llm_naming"), "pending", lambda st_, cap: pending)
        mp.setattr(_m("llm_naming"), "name_one", fake_name_one)
        _m("llm_naming").run(None, _m("llm").ChatLLM(api_key="k"), _Budget(), NOW, cap=20)
    assert len(calls) == 1


@settings(max_examples=30)
@given(st.lists(st.sampled_from([429, 500, 503]), min_size=1, max_size=6))
@example([429, 429, 429, 429])
def test_rate_limited_model_falls_back_to_the_second_model(errors):
    """a58fb65: when the main free model was rate-limited the call failed, though the lite model
    has its own free quota."""
    seen = []

    def handler(request):
        model = json.loads(request.content)["model"]
        seen.append(model)
        if model == _m("llm").DEFAULT_MODEL:
            return httpx.Response(errors[min(len(seen) - 1, len(errors) - 1)])
        return httpx.Response(200, json={"choices": [{"message": {"content": "{\"ok\": true}"}}]})

    with pytest.MonkeyPatch.context() as mp:
        mp.delenv("LLM_BASE_URL", raising=False)
        mp.delenv("LLM_MODEL", raising=False)
        mp.delenv("LLM_FALLBACK_MODEL", raising=False)
        mp.setattr(_m("llm").time, "sleep", lambda s: None)
        chat = _m("llm").ChatLLM(api_key="k", client=httpx.Client(transport=httpx.MockTransport(handler)),
                           min_interval=0)
        res = chat.respond("hi")
    assert res.text == "{\"ok\": true}"


# ------------------------------------------------------------------ claim checks

@given(st.from_regex(r"[a-z]{3,10}\.(com|org|net)", fullmatch=True), st.from_regex(r"[a-z0-9]{1,10}", fullmatch=True))
@example("quantumlab.org", "ecc-estimate")
def test_hn_story_link_counts_as_primary_evidence(host, path):
    """7f5ed5c: an HN story's own link (the page its title makes claims about) was filed as
    discussion, so claim checks of HN breakouts could never cite a primary source."""
    cc = _m("claimcheck")
    assume(not any(host == h or host.endswith("." + h) for h in cc.SKIP_HOSTS + cc.PRIMARY_HOSTS))
    post = mk("hn", "4242", "Small lab ships thing", body=f"https://{host}/{path}")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(_m("claimcheck"), "fetch_primary_text", lambda row, client, token="": "page text")
        mp.setattr(_m("claimcheck"), "page_text", lambda url, client: ("Title", "page text"))
        rows = _m("claimcheck").build_sources(post, None)
    linked = [r for r in rows[1:] if r.url == f"https://{host}/{path}"]
    assert linked and linked[0].kind == "primary"


# ------------------------------------------------------------------ store and link keys

@given(st.lists(st.floats(-1e3, 1e3, allow_nan=False, width=32), min_size=1, max_size=384))
@example([0.25, -0.5, 1.0])
def test_pgvector_values_decode_to_float_arrays(values):
    """e264bcf: PostgresStore read pgvector's Vector object with np.asarray, which fails, so
    embeddings and centroids could not be loaded back. (Before the fix the decode was inline;
    the fallback below is that exact expression.)"""
    from pgvector import Vector
    old_inline = lambda v: np.asarray(v, dtype=np.float32) if v is not None else None
    decode = getattr(_m("store"), "_vec", None) or old_inline
    out = decode(Vector(values))
    assert out.dtype == np.float32 and out.shape == (len(values),)
    assert np.allclose(out, np.asarray(values, dtype=np.float32))


PLAIN = st.from_regex(r"[a-z]{5,10}", fullmatch=True).filter(lambda n: n not in _m("links")._GENERIC_NAMES
                                                                 and not n.startswith("awesome"))
OWNER = st.from_regex(r"[A-Za-z][a-z]{3,9}", fullmatch=True)


@given(PLAIN, OWNER, OWNER)
@example("mirage", "Cactus", "Bytedance")
def test_plain_names_link_only_with_matching_owners(name, owner_a, owner_b):
    """a3bf465: dictionary-like names ("mirage") linked unrelated repos, models and papers into one topic."""
    paper = mk("arxiv", "2612.3", f"{name.upper()}: Unlocking Proactive Video Understanding")
    model = mk("hf", f"model:{owner_a}/{name}", f"{owner_a}/{name}")
    repo = mk("github", f"{owner_b}/{name}", f"{owner_b}/{name}")
    assert not (_m("links").keys_for(paper) & _m("links").keys_for(model))
    if owner_a.lower()[:4] != owner_b.lower()[:4]:
        assert not (_m("links").keys_for(model) & _m("links").keys_for(repo))
