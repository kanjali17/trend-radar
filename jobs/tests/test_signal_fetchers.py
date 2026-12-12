import json
from datetime import datetime, timezone
from pathlib import Path

import httpx

from jobs import voices
from jobs.fetchers import hn_voices, x_search

FIX = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 12, tzinfo=timezone.utc)


def load(name):
    return json.loads((FIX / name).read_text())


def test_query_quotes_phrases_dedupes_and_fits_the_limit():
    q = x_search.build_query("Gemini 3.8 Flash", ["gemini", "Gemini 3.8 Flash", "AI", "long-context"])
    assert q == '("Gemini 3.8 Flash" OR gemini OR "long-context") -is:retweet -is:reply lang:en'
    long = x_search.build_query("x" * 100, [f"term{i}" * 20 for i in range(20)])
    assert len(long) <= x_search.QUERY_MAX and long.startswith('(' + "x" * 100)


def test_query_keeps_short_model_names_and_quotes_operators():
    assert x_search.build_query("o3", ["R1"]) == "(o3) -is:retweet -is:reply lang:en"
    q = x_search.build_query("C# 14", ["$NVDA", "lang:ja", "#AI"])
    assert q == '("C# 14" OR "$NVDA" OR "lang:ja" OR "#AI") -is:retweet -is:reply lang:en'
    assert x_search.build_query("", []) is None
    assert x_search.build_query("y" * 600) is None


def test_search_and_users_bill_per_resource_and_join():
    calls = []

    def handler(req: httpx.Request):
        calls.append(req)
        if req.url.path.endswith("/search/recent"):
            assert "expansions" not in req.url.params      # authors are bought separately, once
            return httpx.Response(200, json=load("x_search_recent.json"))
        return httpx.Response(200, json=load("x_users.json"))

    xs = x_search.XSearch("t", httpx.Client(transport=httpx.MockTransport(handler)))
    raw = xs.search("q", NOW)
    authors = xs.users(sorted({r["author_id"] for r in raw}))
    assert round(xs.spent, 3) == round(4 * 0.005 + 3 * 0.010, 3)
    posts = x_search.to_posts(raw, authors)
    assert [p.external_id[-1] for p in posts] == ["1", "2", "3"]     # unknown author skipped
    assert posts[0].url == "https://x.com/evals_eng/status/1867000000000000001"
    assert posts[0].reposts == 102 and posts[0].links == ["https://github.com/acme/evals"]
    assert posts[2].links == ["https://arxiv.org/abs/2612.01234"]       # links to X itself dropped


def test_fixture_posts_through_the_voice_filter():
    raw = x_search.parse_posts(load("x_search_recent.json"))
    posts = x_search.to_posts(raw, x_search.parse_users(load("x_users.json")))
    kept, receipt = voices.screen(posts, NOW)
    handles = {p.author.handle: v for p, v in kept}
    assert set(handles) == {"evals_eng", "AnthropicAI"}
    assert handles["AnthropicAI"].tier == "known" and handles["evals_eng"].sourced
    assert receipt["bait"] == 1


def test_error_status_raises():
    xs = x_search.XSearch("t", httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(429, text="slow"))))
    try:
        xs.search("q", NOW)
    except RuntimeError as exc:
        assert "429" in str(exc)
    else:
        raise AssertionError("expected an error")


def test_estimate():
    assert x_search.estimate(8, 25) == 8 * 25 * 0.005 + 8 * 25 * 0.6 * 0.010


def test_long_posts_use_the_full_note_text():
    payload = {"data": [{"id": "9", "author_id": "1", "text": "Short cut-off text https://t.co/x",
                         "note_tweet": {"text": "The full long write-up " * 20,
                                        "entities": {"urls": [{"expanded_url": "https://arxiv.org/abs/1"}]}}}]}
    [r] = x_search.parse_posts(payload)
    assert r["text"].startswith("The full long write-up") and r["links"] == ["https://arxiv.org/abs/1"]


def test_hn_ranked_order_breadth_first_and_full_hrefs():
    tree = {"children": [
        {"id": 1, "type": "comment", "author": "a", "text": "old", "children": [
            {"id": 11, "type": "comment", "author": "c", "text": "reply", "children": []}]},
        {"id": 2, "type": "comment", "author": "b",
         "text": 'see <a href="https:&#x2F;&#x2F;arxiv.org&#x2F;abs&#x2F;2612.01234v2#section-4-evaluation">https://arxiv.org/abs/2612.01234v2#section-4-evalu...</a>',
         "children": []}]}
    raw = hn_voices.parse_tree(tree, rank=[2, 1])
    assert [r["id"] for r in raw] == ["2", "1", "11"]
    assert raw[0]["links"] == ["https://arxiv.org/abs/2612.01234v2#section-4-evaluation"]


def test_hn_tree_two_levels_and_users():
    raw = hn_voices.parse_tree(load("hn_item_tree.json"))
    assert [r["id"] for r in raw] == ["43", "44"]
    assert raw[0]["text"].startswith("We swapped it")
    vet = hn_voices.parse_user({"id": "veteran", "karma": 8200, "created": 1300000000, "about": "Staff engineer"})
    assert vet.karma == 8200 and vet.created_at.year == 2011
    assert hn_voices.parse_user(None) is None
    posts = hn_voices.to_posts(raw, {"veteran": vet})
    assert len(posts) == 1 and posts[0].url.endswith("id=43")
    assert voices.judge(posts[0], NOW).keep
