"""Free-source paths: Gemini (OpenAI-compatible) client, HN comment takes, HN and Bluesky breakouts."""
import json
from datetime import datetime, timezone

import httpx

from jobs import explain
from jobs.fetchers import bluesky
from jobs.fetchers.hn_breakouts import fetch_hn_breakouts
from jobs.llm import ChatLLM
from jobs.models import Item
from jobs.score import breakout_ratio, engagement_total

NOW = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
T = int(NOW.timestamp())


def client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_chat_llm_sends_json_mode_and_retries_429(monkeypatch):
    calls = []

    def handler(req):
        calls.append(json.loads(req.content))
        if len(calls) == 1:
            return httpx.Response(429, json={"error": "slow down"})
        assert req.url.path.endswith("/chat/completions")
        assert req.headers["authorization"] == "Bearer k"
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"ok": true}'}}]})

    llm = ChatLLM(api_key="k", client=client(handler), min_interval=0)
    import jobs.llm as m
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    res = llm.respond("hi", max_output_tokens=100)
    assert res.text == '{"ok": true}' and res.cost_usd == 0
    assert calls[-1]["model"] == "gemini-3.8-flash" and calls[-1]["response_format"] == {"type": "json_object"}


def test_community_takes_from_hn_comments():
    long = "I tried this on my own GPU cluster and the speedup is real, but only for long contexts. " * 2

    def handler(req):
        if req.url.path.endswith("/item/100.json"):
            return httpx.Response(200, json={"id": 100, "kids": [1, 2, 3]})
        if req.url.path.endswith("/item/1.json"):
            return httpx.Response(200, json={"id": 1, "by": "alice", "text": long, "time": T})
        if req.url.path.endswith("/item/2.json"):
            return httpx.Response(200, json={"id": 2, "by": "bob", "text": "short", "time": T})
        return httpx.Response(200, json={"id": 3, "deleted": True})

    items = [Item(source="hn", external_id="100", url="https://news.ycombinator.com/item?id=100",
                  title="Show HN: Fast KV", score=300, comments=50)]
    rows = explain.community_takes(client(handler), items)
    assert [(r.kind, r.author, r.url) for r in rows] == [("post", "alice", "https://news.ycombinator.com/item?id=1")]


def test_takes_may_cite_post_sources():
    from jobs.explain import SourceRow, finalize
    from jobs.schemas import parse_explainer

    srcs = [SourceRow("origin", "o", "GitHub", None, "https://github.com/a/b", None, None, id=1),
            SourceRow("post", "c", "Hacker News", "alice", "https://news.ycombinator.com/item?id=1", None, None, id=2)]
    out = finalize(parse_explainer({"takes": [{"side": "bear", "text": "t", "author": "alice", "source_id": 2},
                                              {"side": "bull", "text": "t", "author": "x", "source_id": 1}]}), srcs)
    assert [t.source_id for t in out.takes] == [2]


def test_hn_breakouts_use_author_median():
    hits = {"hits": [{"objectID": "9", "title": "Show HN: I built an open-source LLM router", "url": "https://github.com/me/r",
                      "author": "newbie", "points": 400, "num_comments": 120, "created_at_i": T - 3600}]}

    def handler(req):
        if "search_by_date" in req.url.path:
            return httpx.Response(200, json=hits)
        if "/user/" in req.url.path:
            return httpx.Response(200, json={"id": "newbie", "karma": 42})
        return httpx.Response(200, json={"hits": [{"objectID": str(i), "points": 3, "num_comments": 1} for i in range(5)]})

    items, medians = fetch_hn_breakouts(client(handler), NOW)
    (it,) = items
    assert it.author_followers == 42 and medians == {"9": 4}
    assert engagement_total(it) == 520
    assert breakout_ratio(520, None, medians["9"], floor=30) == 520 / 30


def test_bluesky_parse():
    posts = [{"uri": "at://did:plc:abc/app.bsky.feed.post/3kxyz", "author": {"did": "did:plc:abc", "handle": "dev.bsky.social"},
              "record": {"text": "New 3B model beats GPT-4 on math", "createdAt": "2026-12-10T09:00:00Z",
                         "facets": [{"features": [{"uri": "https://arxiv.org/abs/2612.1"}]}]},
              "likeCount": 900, "repostCount": 100, "quoteCount": 20, "replyCount": 40}]
    (it,) = bluesky.parse(posts, {"did:plc:abc": {"followersCount": 800}})
    assert it.url == "https://bsky.app/profile/dev.bsky.social/post/3kxyz"
    assert it.author_followers == 800 and it.reposts == 120 and "https://arxiv.org/abs/2612.1" in it.body


def test_chat_llm_falls_back_when_rate_limited(monkeypatch):
    seen = []

    def handler(req):
        model = json.loads(req.content)["model"]
        seen.append(model)
        if model == "gemini-3.8-flash":
            return httpx.Response(429, json={"error": "quota"})
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    import jobs.llm as m
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    llm = ChatLLM(api_key="k", client=client(handler), min_interval=0)
    assert llm.respond("hi").text == "{}"
    assert seen == ["gemini-3.8-flash"] * 3 + ["gemini-3.1-flash-lite"]
    assert llm.model == "gemini-3.1-flash-lite"


def test_hn_story_link_is_primary_evidence():
    from jobs import claimcheck

    def handler(req):
        return httpx.Response(200, headers={"content-type": "text/html"},
                              text="<html><title>Theta</title><body>We trained a model on weights.</body></html>")

    post = Item(source="hn", external_id="9", url="https://news.ycombinator.com/item?id=9", title="Theta – a model",
                body="https://weightspacelabs.ai/theta/\nhttps://example.com/other", author="goatley", score=500)
    rows = claimcheck.build_sources(post, client(handler))
    assert [(r.kind, r.url) for r in rows] == [
        ("post", "https://news.ycombinator.com/item?id=9"),
        ("primary", "https://weightspacelabs.ai/theta/"),
        ("discussion", "https://example.com/other"),
    ]
    assert rows[0].text.startswith("Theta – a model")
