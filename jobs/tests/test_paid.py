"""Phase 3/4 logic: JSON validation drops unsourced output, budget guard, xAI parsing,
breakout ratio and X API parsing. No network: xAI is faked."""
from datetime import datetime, timedelta, timezone

import pytest

from jobs import explain
from jobs.budget import Budget, month_start
from jobs.claimcheck import finalize as cc_finalize
from jobs.explain import SourceRow, build_sources, finalize, x_takes
from jobs.fetchers.x_breakouts import parse as parse_x
from jobs.models import Item
from jobs.schemas import ClaimCheckOut, parse_claimcheck, parse_explainer, remap_ids
from jobs.score import breakout_ratio, engagement_first_6h
from jobs.xai import XAIResult, citations_of, cost_of, output_text, parse_json

NOW = datetime(2026, 12, 8, 12, tzinfo=timezone.utc)


def src(i, kind, url=None, evidence=None):
    return SourceRow(kind, f"s{i}", "X" if kind == "x_post" else "GitHub", "a",
                     url or f"https://example.com/{i}", None, None, id=100 + i,
                     evidence=kind == "primary" if evidence is None else evidence)


SOURCES = [src(1, "origin", "https://github.com/a/b", evidence=True), src(2, "discussion"),
           src(3, "x_post", "https://x.com/u/status/1")]


# ---------------------------------------------------------------- explainer validation

def test_unsourced_elements_are_dropped():
    out = parse_explainer({
        "summary": [{"text": "Cited.", "source_ids": [1]}, {"text": "No cite.", "source_ids": []},
                    {"text": "Bad cite.", "source_ids": [9]}, {"text": "Half bad.", "source_ids": [1, 9]}],
        "legit_rows": [{"claim": "c", "finding": "f", "status": "ok", "source_ids": [1]},
                       {"claim": "c2", "finding": "f2", "source_ids": []}],
        "takes": [{"side": "bull", "text": "t", "author": "u", "source_id": 3},
                  {"side": "bear", "text": "not a post", "author": "u", "source_id": 2}],
        "timeline": [{"date": "2026-12-01", "event": "e", "source_id": 1},
                     {"date": "2026-12-02", "event": "e2", "source_id": 7}],
        "legit_verdict": "verified", "legit_confidence": "high",
        "action": "try", "action_url": "https://github.com/a/b",
        "interest_tags": ["python", "made-up"],
    })
    out = finalize(out, SOURCES)
    assert [s.text for s in out.summary] == ["Cited."]
    assert out.summary[0].source_ids == [101]
    assert len(out.legit_rows) == 1 and out.legit_verdict == "verified"
    assert [t.source_id for t in out.takes] == [103]
    assert [e.source_id for e in out.timeline] == [101]
    assert out.interest_tags == ["python"]
    assert out.action == "try"


def test_verdict_without_primary_source_is_too_early():
    out = parse_explainer({"legit_verdict": "verified", "legit_confidence": "high",
                           "legit_rows": [{"claim": "c", "finding": "f", "source_ids": [2]}]})
    out = finalize(out, SOURCES)
    assert (out.legit_verdict, out.legit_confidence) == ("too_early", "low")


def _verdict_citing_first_source(items):
    sources = build_sources(items)
    for i, s in enumerate(sources, 1):
        s.id = 100 + i
    out = parse_explainer({"summary": [{"text": "x", "source_ids": [1]}],
                           "legit_verdict": "verified", "legit_confidence": "high",
                           "legit_rows": [{"claim": "beats GPT", "finding": "yes", "status": "ok", "source_ids": [1]}]})
    return sources[0], finalize(out, sources)


def test_discussion_origin_cannot_back_a_verdict():
    origin, out = _verdict_citing_first_source([
        Item(source="hn", external_id="1", url="https://news.ycombinator.com/item?id=1", title="X beats GPT",
             score=300, comments=50, posted_at=NOW - timedelta(hours=10)),
        Item(source="reddit", external_id="t3_z", url="https://reddit.com/r/x/t3_z", title="X beats GPT?",
             score=100, comments=20, posted_at=NOW - timedelta(hours=5))])
    assert (origin.kind, origin.site) == ("origin", "Hacker News")
    assert (out.legit_verdict, out.legit_confidence) == ("too_early", "low")


def test_primary_origin_backs_a_verdict():
    origin, out = _verdict_citing_first_source([
        Item(source="github", external_id="a/b", url="https://github.com/a/b", title="a/b", stars=900,
             posted_at=NOW - timedelta(days=2)),
        Item(source="hn", external_id="1", url="https://news.ycombinator.com/item?id=1", title="a/b is out",
             score=300, comments=50, posted_at=NOW - timedelta(hours=10))])
    assert (origin.kind, origin.site) == ("origin", "GitHub")
    assert out.legit_verdict == "verified"


def test_action_url_must_be_a_source():
    no_evidence = [src(2, "discussion"), src(3, "x_post", "https://x.com/u/status/1")]
    out = finalize(parse_explainer({"action": "read", "action_url": "https://made.up/"}), no_evidence)
    assert out.action is None and out.action_url is None
    out = finalize(parse_explainer({"action": "skip"}), SOURCES)
    assert out.action is None


def test_action_url_matches_source_loosely_or_falls_back_to_primary():
    out = finalize(parse_explainer({"action": "try", "action_url": "http://www.github.com/a/b/"}), SOURCES)
    assert (out.action, out.action_url) == ("try", "https://github.com/a/b")
    out = finalize(parse_explainer({"action": "try", "action_url": "https://made.up/"}), SOURCES)
    assert (out.action, out.action_url) == ("try", "https://github.com/a/b")


def test_action_meta_must_match_action_type():
    out = finalize(parse_explainer({"action": "try", "action_url": "https://github.com/a/b",
                                    "action_meta": "~15 min read"}), SOURCES)
    assert out.action == "try" and out.action_meta is None
    out = finalize(parse_explainer({"action": "read", "action_url": "https://github.com/a/b",
                                    "action_meta": "12 min read"}), SOURCES)
    assert out.action_meta == "12 min read"


def test_invalid_elements_dropped_not_whole_object():
    out = parse_explainer({"summary": [{"text": "ok", "source_ids": [1]}, {"nope": 1}],
                           "timeline": [{"date": "last week", "event": "e", "source_id": 1}]})
    assert len(out.summary) == 1 and out.timeline == []


# ---------------------------------------------------------------- claim check validation

def test_claimcheck_needs_evidence_beyond_the_post():
    sources = [src(1, "x_post"), src(2, "primary")]
    out = parse_claimcheck({"verdict": "checks_out", "claim_rows": [
        {"claim": "a", "finding": "only the post", "source_ids": [1]},
        {"claim": "b", "finding": "paper says so", "source_ids": [1, 2]}],
        "context": {"text": "ctx", "source_ids": [5]}})
    out = cc_finalize(out, sources)
    assert [r.claim for r in out.claim_rows] == ["b"] and out.verdict == "checks_out"
    assert out.context is None


def test_claimcheck_no_rows_is_unverified():
    out = cc_finalize(ClaimCheckOut(verdict="false"), [src(1, "x_post")])
    assert out.verdict == "unverified"


def test_claim_summary_needs_a_valid_citation():
    sources = [src(1, "x_post"), src(2, "primary")]
    out = cc_finalize(parse_claimcheck({"claim_summary": "A 3B model", "claim_summary_source_ids": [1, 2]}), sources)
    assert (out.claim_summary, out.claim_summary_source_ids) == ("A 3B model", [101, 102])
    for ids in ([], [1, 9], None):
        out = cc_finalize(parse_claimcheck({"claim_summary": "A 3B model", "claim_summary_source_ids": ids}), sources)
        assert (out.claim_summary, out.claim_summary_source_ids) == (None, [])


# ---------------------------------------------------------------- cited one-liners and glossary

def test_remap_ids_maps_positions_or_drops_the_whole_list():
    pos = {1: 101, 2: 102}
    assert remap_ids([2, 1], pos) == [102, 101]
    assert remap_ids([1, 9], pos) == []
    assert remap_ids([], pos) == []


CITED = {"summary": [{"text": "Cited.", "source_ids": [1]}],
         "affects": "Python devs", "affects_source_ids": [2],
         "action": "skip", "action_reason": "Only matters to kernel hackers.", "action_source_ids": [1, 2],
         "glossary": [{"term": "LoRA", "definition": "A cheap fine-tune.", "source_ids": [1]},
                      {"term": "MoE", "definition": "Many experts.", "source_ids": []},
                      {"term": "KV", "definition": "A cache.", "source_ids": [1, 9]},
                      {"term": "RAG", "definition": "Retrieval.", "source_ids": 2}]}


def test_cited_affects_reason_and_glossary_survive_with_stored_ids():
    out = finalize(parse_explainer(CITED), SOURCES)
    assert (out.affects, out.affects_source_ids) == ("Python devs", [102])
    assert (out.action, out.action_reason, out.action_source_ids) == ("skip", "Only matters to kernel hackers.", [101, 102])
    assert [(g.term, g.source_ids) for g in out.glossary] == [("LoRA", [101]), ("RAG", [102])]


@pytest.mark.parametrize("ids", [[], [9], [1, 9], None])
def test_uncited_affects_and_skip_reason_are_dropped(ids):
    out = finalize(parse_explainer({**CITED, "affects_source_ids": ids, "action_source_ids": ids}), SOURCES)
    assert (out.affects, out.affects_source_ids) == (None, [])
    assert (out.action_reason, out.action_source_ids) == (None, [])
    assert out.action is None                      # a skip without a cited reason is not shown


def test_missing_id_fields_count_as_uncited():
    old = {k: v for k, v in CITED.items() if not k.endswith("source_ids")}
    old["glossary"] = [{"term": "LoRA", "definition": "A cheap fine-tune."}]
    out = finalize(parse_explainer(old), SOURCES)
    assert out.affects is None and out.action is None and out.glossary == []


def test_try_action_survives_without_a_reason():
    out = finalize(parse_explainer({**CITED, "action": "try", "action_url": "https://github.com/a/b",
                                    "action_reason": None}), SOURCES)
    assert out.action == "try" and out.action_source_ids == []


# ---------------------------------------------------------------- budget

def test_budget_stops_at_monthly_limit_and_run_cap():
    b = Budget(month_to_date=84.0, limit=85.0)
    assert b.can_spend(0.5)
    b.record("x", 0.9)
    assert not b.can_spend(0.2)
    b = Budget(month_to_date=0, limit=85, run_cap=1.0)
    b.record("x", 0.95)
    assert not b.can_spend(0.1)


def test_month_start():
    assert month_start(NOW) == datetime(2026, 12, 1, tzinfo=timezone.utc)


# ---------------------------------------------------------------- xAI parsing

def test_cost_prefers_ticks_then_estimates():
    assert cost_of({"cost_in_usd_ticks": 2_500_000_000}) == pytest.approx(0.25)
    est = cost_of({"input_tokens": 1_000_000, "output_tokens": 1_000_000,
                   "server_side_tool_usage_details": {"x_posts_fetched": 10}})
    assert est == pytest.approx(1.25 + 2.5 + 0.05)


def test_output_text_citations_and_json():
    payload = {"output": [{"type": "message", "content": [{"type": "output_text", "text": "```json\n[{\"a\": 1}]\n```",
               "annotations": [{"type": "url_citation", "url": "https://x.com/u/status/1"}]}]}],
               "citations": ["https://x.com/u/status/1", "https://x.com/v/status/2"]}
    assert parse_json(output_text(payload)) == [{"a": 1}]
    assert citations_of(payload) == ["https://x.com/u/status/1", "https://x.com/v/status/2"]
    assert parse_json('Sure! {"x": [1]} trailing') == {"x": [1]}
    with pytest.raises(ValueError):
        parse_json("no json here")


class FakeXAI:
    enabled = True

    def __init__(self, text, citations):
        self.result = XAIResult(text, citations, 0.12, {})

    def respond(self, *a, **k):
        return self.result


def test_x_takes_keeps_only_cited_posts():
    text = ('[{"url": "https://twitter.com/real/status/11", "handle": "real", "text": "big", "side": "bull", "likes": 1200},'
            ' {"url": "https://x.com/fake/status/22", "handle": "fake", "text": "made up", "side": "bear"}]')
    b = Budget(0, 85)
    rows = x_takes(FakeXAI(text, ["https://x.com/real/status/11"]), b, "Topic", None, [], NOW)
    assert [r.url for r in rows] == ["https://x.com/real/status/11"]
    assert rows[0].engagement == "1,200 likes" and b.spent == pytest.approx(0.12)


def test_x_takes_skipped_when_over_budget():
    assert x_takes(FakeXAI("[]", []), Budget(85, 85), "T", None, [], NOW) == []


def test_generate_retries_once_on_bad_json():
    calls = []

    class Flaky(FakeXAI):
        def respond(self, *a, **k):
            calls.append(1)
            return XAIResult("oops" if len(calls) == 1 else '{"summary": []}', [], 0.01, {})

    out = explain.generate(Flaky("", []), Budget(0, 85), {"name": "T", "slug": "t"}, SOURCES)
    assert out is not None and len(calls) == 2


# ---------------------------------------------------------------- sources + breakouts

def test_build_sources_orders_origin_primary_discussion():
    items = [
        Item(source="hn", external_id="1", url="https://news.ycombinator.com/item?id=1", title="HN",
             score=300, comments=100, posted_at=NOW - timedelta(hours=5)),
        Item(source="github", external_id="a/b", url="https://github.com/a/b", title="a/b", stars=900,
             posted_at=NOW - timedelta(days=2)),
        Item(source="arxiv", external_id="2612.1", url="https://arxiv.org/abs/2612.1", title="Paper",
             posted_at=NOW - timedelta(days=1)),
    ]
    rows = build_sources(items)
    assert [(r.kind, r.site) for r in rows] == [("origin", "GitHub"), ("primary", "arXiv"), ("discussion", "Hacker News")]


def test_breakout_ratio():
    assert breakout_ratio(5000, 1_000, None) == 100        # floor 50 beats 1% of 1k followers
    assert breakout_ratio(5000, 100_000, None) == 5        # 1% of followers = 1,000
    assert breakout_ratio(5000, 100_000, 2_500) == 2       # median beats followers
    assert breakout_ratio(0, None, None) == 0


def test_engagement_first_6h_scales_older_posts():
    it = Item(source="x", external_id="1", url="u", likes=1000, reposts=100, comments=100,
              posted_at=NOW - timedelta(hours=3))
    assert engagement_first_6h(it, NOW) == 1200
    it.posted_at = NOW - timedelta(hours=12)
    assert engagement_first_6h(it, NOW) == 600


def test_parse_x_payload():
    payload = {
        "data": [{"id": "190", "author_id": "7", "text": "We trained a 3B model that beats X https://t.co/z",
                  "created_at": "2026-12-08T09:00:00.000Z",
                  "public_metrics": {"like_count": 4200, "retweet_count": 300, "quote_count": 50,
                                     "reply_count": 120, "impression_count": 900000},
                  "entities": {"urls": [{"expanded_url": "https://github.com/small/model"}]}}],
        "includes": {"users": [{"id": "7", "username": "small_dev", "name": "Small Dev",
                                "public_metrics": {"followers_count": 1800}}]},
    }
    (it,) = parse_x(payload)
    assert it.url == "https://x.com/small_dev/status/190"
    assert it.author_followers == 1800 and it.likes == 4200 and it.reposts == 350 and it.views == 900000
    assert "https://github.com/small/model" in it.body
    assert it.posted_at == datetime(2026, 12, 8, 9, tzinfo=timezone.utc)
