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
    "glossary": [{"term": "ASR", "definition": "Speech to text"}],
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

    # ---- explainers
    monkeypatch.setattr(explain.httpx, "Client", lambda **kw: mock_client())
    res = explain.run(conn, FakeXAI(EXPLAINER), Budget(0, 85), now=NOW)
    assert res["explained"] and not res["failed"]
    with conn.cursor() as cur:
        cur.execute("select topic_id, summary, action, legit_verdict from explainers limit 1")
        tid, summary, action, verdict = cur.fetchone()
        cur.execute("select id from sources where topic_id = %s order by id", (tid,))
        src_ids = [r[0] for r in cur.fetchall()]
        cur.execute("select verdict from verdict_log where topic_id = %s", (tid,))
        logged = cur.fetchone()
    assert [s["text"] for s in summary] == ["A thing launched."]
    assert all(i in src_ids for s in summary for i in s["source_ids"])
    assert action is None                           # action_url wasn't a source
    # verdict survives only if source [1] was an origin/primary source
    assert (logged is not None) == (verdict != "too_early")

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
    cc = json.dumps({"claim_summary": "A 3B model", "verdict": "checks_out",
                     "claim_rows": [{"claim": "3B", "finding": "README says 3B", "status": "ok", "source_ids": [2]}],
                     "context": {"text": "Small lab.", "source_ids": [1, 2]}})
    monkeypatch.setenv("SUPABASE_DB_URL", DSN)
    monkeypatch.setenv("X_API_BEARER_TOKEN", "test")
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
        cur.execute("select claim_summary, verdict from breakouts")
        assert cur.fetchone() == ("A 3B model", "checks_out")
        cur.execute("select count(*) from sources where breakout_id is not null")
        assert cur.fetchone()[0] == len(srcs)       # old sources replaced, not duplicated
