"""Bug-regression properties for fixes merged on Dec 12 after the first round: aggregator link keys
(000b5db), repo-host lookalikes (3ca9d6b), the two-source rule for papers (adc9736), the LLM daily
quota (062241c) and the in-memory rank step (c4de9f0, 80481b2).

Each test fails on the code just before its fix and passes now.
"""
import json
from datetime import datetime, timedelta, timezone

import httpx
from hypothesis import assume, example, given, settings
from hypothesis import strategies as st

from jobs import links
from jobs import llm as llm_mod
from jobs.models import Item, Topic
from jobs.store import MemoryStore

NOW = datetime(2026, 12, 12, 12, tzinfo=timezone.utc)
word = st.from_regex(r"[a-z]{3,10}", fullmatch=True)
host = st.from_regex(r"[a-z]{4,10}\.(com|org|net|io)", fullmatch=True)


@given(agg=st.sampled_from(["techmeme.com", "lobste.rs", "news.example-agg.com"]), story=host,
       path=st.lists(word, min_size=1, max_size=3).map("/".join), n=st.integers(1, 999999))
@example(agg="techmeme.com", story="theverge.com", path="2026/openai-gpt", n=261212)
def test_aggregator_entries_key_by_the_article_they_link(agg, story, path, n):
    """000b5db: an aggregator entry (Techmeme) links its own permalink first, so it was keyed by that
    permalink and never met the HN story linking the same article."""
    assume(story != agg)
    article = f"https://{story}/{path}"
    entry = Item(source="news", external_id=f"{agg}/{n}", url=f"https://{agg}/{n}", title="A story",
                 body=f"https://{agg}/{n}p1 {article}")
    hn_story = Item(source="hn", external_id=str(n), url=f"https://news.ycombinator.com/item?id={n}",
                    title="A story", body=article)
    assert links.keys_for(entry) & links.keys_for(hn_story)


@given(prefix=st.sampled_from(["docs.github.com/en", "gist.github.com", "api.github.com/repos",
                               "docs.huggingface.co", "status.huggingface.co"]),
       a=word, b=word)
@example(prefix="docs.github.com/en", a="actions", b="quickstart")
def test_github_and_hf_lookalike_hosts_are_not_repos(prefix, a, b):
    """3ca9d6b: docs.github.com, gist and other github.com subdomains were read as gh:<owner>/<repo>
    keys, tying unrelated stories together."""
    it = Item(source="hn", external_id="1", url="https://news.ycombinator.com/item?id=1", title="x",
              body=f"https://{prefix}/{a}/{b}")
    assert not [k for k in links.keys_for(it) if k.startswith(("gh:", "hf:"))]


@settings(max_examples=40)
@given(arxiv_id=st.from_regex(r"2612\.[0-9]{5}", fullmatch=True), title=st.sampled_from(
    ["Sparse attention at scale", "A new optimizer for small models", "Video diffusion with memory"]))
@example(arxiv_id="2612.01234", title="Sparse attention at scale")
def test_a_papers_arxiv_and_hf_listings_are_one_source(arxiv_id, title):
    """adc9736: the two-source rule counted a paper's arXiv and HF Papers listings as two sources,
    so a paper nobody discussed showed on the Radar. Runs the real clustering step (pipeline.compute)."""
    from jobs import pipeline
    from jobs.embed import HashEmbedder
    from jobs.store import State
    when = datetime(2026, 12, 12, 6, tzinfo=timezone.utc)
    items = {1: Item(source="arxiv", external_id=arxiv_id, url=f"https://arxiv.org/abs/{arxiv_id}", title=title,
                     posted_at=when, id=1),
             2: Item(source="hf", external_id=f"paper:{arxiv_id}", url=f"https://huggingface.co/papers/{arxiv_id}",
                     title=title, likes=40, posted_at=when, id=2)}
    state = State(items=items, assigned={}, topics={}, prev_heat={}, slugs=set())
    changes = pipeline.compute(state, HashEmbedder(), 0.5, when + timedelta(hours=3))
    groups = [nt for nt in changes.new_topics if set(nt.item_ids) == {1, 2}]
    assert groups, "the two listings of one paper were not grouped"
    assert groups[0].topic.source_count == 1


DAILY = [
    '{"error": {"code": 429, "details": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}}',
    '{"error": {"code": 429, "message": "Quota exceeded for metric: generate_content_free_tier_requests, '
    'limit: 250, quotaId: GenerateContentRequestsPerDayPerProjectPerModel"}}',
]
OK = '{"choices": [{"message": {"content": "{\\"ok\\": true}"}}]}'


@settings(max_examples=20)
@given(body=st.sampled_from(DAILY))
@example(body=DAILY[0])
def test_a_used_up_daily_quota_goes_straight_to_the_fallback(body):
    """062241c: a daily-quota 429 was retried with 15/30/45 s waits, spending the run on a quota that
    would not come back today."""
    calls, slept = [], []

    def handler(request):
        model = json.loads(request.content)["model"]
        calls.append(model)
        return httpx.Response(429, text=body) if model == "main" else httpx.Response(200, text=OK)

    real_sleep = llm_mod.time.sleep
    llm_mod.time.sleep = slept.append
    try:
        client = llm_mod.ChatLLM(api_key="k", model="main",
                                 client=httpx.Client(transport=httpx.MockTransport(handler)), min_interval=0)
        client.fallback = "lite"
        client.respond("hi")
    finally:
        llm_mod.time.sleep = real_sleep
    assert calls.count("main") == 1
    assert not [s for s in slept if s >= 15]


def _store_with(topic: Topic, items: list[Item]) -> MemoryStore:
    s = MemoryStore()
    s.upsert_items(items, NOW)
    topic.id = 1
    s.topics[1] = topic
    for it in s.items.values():
        s.topic_items.add((1, it.id))
    return s


@settings(max_examples=40)
@given(heat=st.floats(1, 100), days_old=st.floats(15, 120))
@example(heat=88.0, days_old=40.0)
def test_hot_repo_only_topics_are_ranked(heat, days_old):
    """c4de9f0 / 80481b2 (1): the rank step skipped topics carried only by repos and models (old
    posted dates), even when they were trending today, so a hot topic had importance 0."""
    old = NOW - timedelta(days=days_old)
    items = [Item(source="github", external_id="acme/fast-asr", url="https://github.com/acme/fast-asr",
                  title="acme/fast-asr", stars=900, posted_at=old),
             Item(source="hf", external_id="acme/fast-asr", url="https://huggingface.co/acme/fast-asr",
                  title="acme/fast-asr", likes=400, posted_at=old)]
    s = _store_with(Topic(slug="fast-asr", name="Fast ASR", first_seen=old, heat_score=heat, source_count=2), items)
    s.rank_importance(NOW)
    assert s.topics[1].importance > 0


@settings(max_examples=40)
@given(ahead_h=st.floats(1, 72))
@example(ahead_h=12.0)
def test_topics_first_seen_after_the_ranking_time_are_not_ranked(ahead_h):
    """80481b2 (1): the in-memory rank step ignored first_seen, so a backtest as of an earlier time
    scored topics that did not exist yet (Postgres already filtered them)."""
    later = NOW + timedelta(hours=ahead_h)
    items = [Item(source="hn", external_id="9", url="https://news.ycombinator.com/item?id=9", title="Nvidia ships",
                  score=400, comments=100, posted_at=NOW - timedelta(hours=2)),
             Item(source="reddit", external_id="r9", url="https://reddit.com/r/x/comments/r9", title="Nvidia ships",
                  score=400, comments=100, posted_at=NOW - timedelta(hours=2))]
    s = _store_with(Topic(slug="n", name="Nvidia ships", first_seen=later, heat_score=50, source_count=2), items)
    s.rank_importance(NOW)
    assert s.topics[1].importance == 0
