"""End-to-end DB paths for explainers, breakouts and the scorecard, with xAI, X and HTTP faked.
Runs only when TEST_DATABASE_URL is set (CI sets it)."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

from jobs import claimcheck, explain, run_breakouts, run_trends, scorecard
from jobs.budget import Budget
from jobs.config import Settings
from jobs.embed import HashEmbedder
from jobs.fetchers.x_breakouts import parse as parse_x
from jobs.replay import load_raw
from jobs.tests.conftest import NOW
from jobs.tests.test_postgres_store import DSN, store  # noqa: F401  (fixture)
from jobs.xai import XAIResult

_RealClient = httpx.Client
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")


def mock_client():
    def handler(req: httpx.Request):
        if req.url.host == "hn.algolia.com":
            return httpx.Response(200, json={"hits": []})
        if req.url.path.endswith("/readme"):
            return httpx.Response(200, text="# Repo\nIt does the thing in 3B params.")
        if req.url.host == "api.github.com":
            return httpx.Response(200, json={"stargazers_count": 99999})
        return httpx.Response(404)
    return _RealClient(transport=httpx.MockTransport(handler))


class FakeXAI:
    enabled = True

    def __init__(self, text):
        self.text = text

    def respond(self, prompt, **kw):
        if kw.get("tools"):                       # X Search: no cited posts
            return XAIResult("[]", [], 0.05, {})
        return XAIResult(self.text, [], 0.01, {})


EXPLAINER = json.dumps({
    "summary": [{"text": "A thing launched.", "source_ids": [1]}, {"text": "Uncited.", "source_ids": []}],
    "eli5": [{"text": "It helps.", "source_ids": [1]}],
    "legit_verdict": "verified", "legit_confidence": "medium",
    "legit_rows": [{"claim": "Works", "finding": "Paper shows it", "status": "ok", "source_ids": [1]}],
    "timeline": [{"date": "2026-12-01", "event": "Released", "source_id": 1}],
    "glossary": [{"term": "ASR", "definition": "Speech to text", "source_ids": [1]},
                 {"term": "WER", "definition": "Uncited"}],
    "affects": "Speech app devs", "affects_source_ids": [1],
    "action": "read", "action_url": "https://made.up/", "interest_tags": ["research"],
})


def test_explain_scorecard_and_breakouts(store, monkeypatch):  # noqa: F811
    items = load_raw(Path(__file__).parent / "fixtures")
    monkeypatch.setattr(run_trends, "fetch_all", lambda s, only=None: (items, {"replay": "ok"}))
    run_trends.run_once(store, Settings(cluster_threshold=0.5), HashEmbedder(), now=NOW)
    conn = store.conn
    with conn.cursor() as cur:   # the tiny fixture has no multi-source topics; make two visible
        cur.execute("update topics set source_count = 2, heat_score = 50 where id in "
                    "(select topic_id from topic_items group by topic_id order by count(*) desc limit 2)")
    conn.commit()

    # ---- explainers follow the Radar's order: a quiet but important topic beats a louder one
    with conn.cursor() as cur:
        cur.execute("select id from topics where source_count = 2 order by id")
        quiet, loud = [r[0] for r in cur.fetchall()]
        cur.execute("update topics set heat_score = 10, importance = 80 where id = %s", (quiet,))
        cur.execute("update topics set heat_score = 90, importance = 20 where id = %s", (loud,))
    conn.commit()
    monkeypatch.setattr(explain, "TOP_N", 1)
    assert [t["id"] for t in explain.pick_topics(conn, NOW)] == [quiet]
    monkeypatch.setattr(explain, "TOP_N", 10)
    with conn.cursor() as cur:
        cur.execute("update topics set heat_score = 50, importance = 0 where source_count = 2")
    conn.commit()

    # ---- explainers
    monkeypatch.setattr(explain.httpx, "Client", lambda **kw: mock_client())
    res = explain.run(conn, FakeXAI(EXPLAINER), Budget(0, 85), now=NOW)
    assert res["explained"] and not res["failed"]
    with conn.cursor() as cur:
        cur.execute("select topic_id, summary, action, legit_verdict, affects, affects_source_ids, glossary, "
                    "action_source_ids from explainers limit 1")
        tid, summary, action, verdict, affects, affects_ids, glossary, action_ids = cur.fetchone()
        cur.execute("select id from sources where topic_id = %s order by id", (tid,))
        src_ids = [r[0] for r in cur.fetchall()]
        cur.execute("select verdict from verdict_log where topic_id = %s", (tid,))
        logged = cur.fetchone()
    assert [s["text"] for s in summary] == ["A thing launched."]
    assert all(i in src_ids for s in summary for i in s["source_ids"])
    assert action == "read"                         # made-up action_url falls back to the primary source
    assert logged == (verdict,)                     # first verdict logged, too_early included
    assert affects == "Speech app devs" and len(affects_ids) == 1 and affects_ids[0] in src_ids
    assert [(g["term"], g["source_ids"][0] in src_ids) for g in glossary] == [("ASR", True)]
    assert action_ids == []                         # written as '{}', never null, so no backfill loop

    # ---- explainers saved before the cited fields existed are regenerated (within the top-N cap)
    with conn.cursor() as cur:
        cur.execute("update explainers set affects_source_ids = null, generated_at = %s", (NOW,))
    conn.commit()
    assert tid in {t["id"] for t in explain.pick_topics(conn, NOW)}
    monkeypatch.setattr(explain, "TOP_N", 0)            # the backfill obeys the top-N cap
    assert explain.pick_topics(conn, NOW) == []
    monkeypatch.setattr(explain, "TOP_N", 10)
    assert not explain.run(conn, FakeXAI(EXPLAINER), Budget(0, 85), now=NOW)["failed"]
    assert tid not in {t["id"] for t in explain.pick_topics(conn, NOW)}

    # ---- a "too early" verdict is retried once it is CACHE_HOURS old, since evidence may have arrived
    with conn.cursor() as cur:
        cur.execute("update explainers set legit_verdict = 'too_early', generated_at = %s where topic_id = %s", (NOW, tid))
    conn.commit()
    assert tid not in {t["id"] for t in explain.pick_topics(conn, NOW)}
    later = NOW + timedelta(hours=explain.CACHE_HOURS + 1)
    with conn.cursor() as cur:
        cur.execute("select exists (select 1 from topic_items ti join items i on i.id = ti.item_id "
                    "where ti.topic_id = %s and i.source in ('github', 'hf', 'arxiv', 'rss'))", (tid,))
        has_evidence = cur.fetchone()[0]
    assert (tid in {t["id"] for t in explain.pick_topics(conn, later)}) == has_evidence
    # ...but not when its only "evidence" is a third-party port, which can never back a verdict
    with conn.cursor() as cur:
        cur.execute("update items set source = 'github', external_id = 'port-' || id, "
                    "url = 'https://github.com/someone/model-' || id || '-mlx-4bit' "
                    "where id in (select item_id from topic_items where topic_id = %s)", (tid,))
    assert tid not in {t["id"] for t in explain.pick_topics(conn, later)}
    conn.rollback()

    # ---- scorecard: pretend the topics are 30 days old
    with conn.cursor() as cur:
        cur.execute("update topics set first_seen = %s", (NOW - timedelta(days=30),))
    conn.commit()
    counts = scorecard.run(conn, mock_client(), NOW)
    assert counts["topics"] > 0
    assert scorecard.run(conn, mock_client(), NOW)["topics"] == 0    # idempotent
    with conn.cursor() as cur:
        cur.execute("select outcome_now, evidence from verdict_reviews")
        rows = cur.fetchall()
    assert all(o in ("stuck", "faded", "too_early") and e for o, e in rows)

    # ---- breakouts
    now = datetime.now(timezone.utc)
    payload = {
        "data": [{"id": "190", "author_id": "7", "text": "We trained a 3B model https://github.com/small/model",
                  "created_at": (now - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                  "public_metrics": {"like_count": 4200, "retweet_count": 300, "quote_count": 0, "reply_count": 100},
                  "entities": {"urls": [{"expanded_url": "https://github.com/small/model"}]}}],
        "includes": {"users": [{"id": "7", "username": "small_dev", "public_metrics": {"followers_count": 1800}}]},
    }
    cc = json.dumps({"claim_summary": "A 3B model", "claim_summary_source_ids": [1, 2], "verdict": "checks_out",
                     "claim_rows": [{"claim": "3B", "finding": "README says 3B", "status": "ok", "source_ids": [2]}],
                     "context": {"text": "Small lab.", "source_ids": [1, 2]}})
    monkeypatch.setenv("SUPABASE_DB_URL", DSN)
    monkeypatch.setenv("X_API_BEARER_TOKEN", "test")
    monkeypatch.setenv("X_BREAKOUTS", "1")
    monkeypatch.setattr(run_breakouts, "fetch_x", lambda bearer, now: (parse_x(payload), 0.015))
    monkeypatch.setattr(run_breakouts, "pick_llm", lambda: FakeXAI(cc))
    monkeypatch.setattr(run_breakouts, "fetch_hn_breakouts", lambda client, now: ([], {}))
    monkeypatch.setattr(claimcheck, "http_client", mock_client)
    import jobs.embed
    monkeypatch.setattr(jobs.embed, "MiniLMEmbedder", lambda cache_dir=None: HashEmbedder())
    assert run_breakouts.main() == 0
    assert run_breakouts.main() == 0                 # second run updates, doesn't duplicate
    with conn.cursor() as cur:
        cur.execute("select count(*), max(breakout_ratio), max(verdict), max(jsonb_array_length(claim_rows)), "
                    "max(jsonb_array_length(hourly_engagement)) from breakouts")
        n, ratio, verdict, nrows, hours = cur.fetchone()
        cur.execute("select kind, url from sources where breakout_id is not null order by id")
        srcs = cur.fetchall()
    assert n == 1 and verdict == "checks_out" and nrows == 1 and hours == 2
    assert ratio == pytest.approx(4600 / 50)
    assert srcs[0] == ("post", "https://x.com/small_dev/status/190") and srcs[1][0] == "primary"

    # ---- a breakout saved before an LLM key existed gets its claim check on the next run
    with conn.cursor() as cur:
        cur.execute("update breakouts set claim_summary = null, verdict = 'unverified', claim_rows = '[]'")
    conn.commit()
    assert run_breakouts.main() == 0
    with conn.cursor() as cur:
        cur.execute("select claim_summary, verdict, claim_summary_source_ids from breakouts")
        summary, verdict, cs_ids = cur.fetchone()
        assert (summary, verdict) == ("A 3B model", "checks_out")
        cur.execute("select id from sources where breakout_id is not null order by id")
        assert cs_ids == [r[0] for r in cur.fetchall()][:2]

    # ---- an uncited claim summary is dropped; the post's own title, citing the post, stands in
    monkeypatch.setattr(run_breakouts, "pick_llm", lambda: FakeXAI(json.dumps({**json.loads(cc), "claim_summary_source_ids": []})))
    with conn.cursor() as cur:
        cur.execute("update breakouts set claim_summary = null")
    conn.commit()
    assert run_breakouts.main() == 0
    with conn.cursor() as cur:
        cur.execute("select b.claim_summary, b.claim_summary_source_ids, i.title from breakouts b join items i on i.id = b.item_id")
        summary, cs_ids, title = cur.fetchone()
        cur.execute("select min(id) from sources where breakout_id is not null")
        assert summary == title[:200] != "A 3B model" and cs_ids == [cur.fetchone()[0]]
        cur.execute("select count(*) from sources where breakout_id is not null")
        assert cur.fetchone()[0] == len(srcs)       # old sources replaced, not duplicated
