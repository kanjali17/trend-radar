"""End to end on Postgres with saved responses: HN comments + X posts -> filter -> stance -> mood."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

from jobs import run_signal
from jobs.budget import Budget
from jobs.tests.test_postgres_store import DSN, store  # noqa
from jobs.tests.test_sentiment import Fake

pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")
FIX = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc)


def seed(conn):
    conn.execute("truncate signal_posts, topic_mood, signal_runs, voice_authors, lab_posts restart identity cascade")
    tid = conn.execute("insert into topics (slug, name, one_liner, source_count, heat_score) "
                       "values ('m8b', '8B model', 'A small open model', 2, 90) returning id").fetchone()[0]
    iid = conn.execute("insert into items (source, external_id, url, title, score, comments) "
                       "values ('hn', '42', 'https://news.ycombinator.com/item?id=42', '8B model', 300, 80) "
                       "returning id").fetchone()[0]
    conn.execute("insert into topic_items values (%s, %s)", (tid, iid))
    conn.commit()
    return tid


def transport(counts, labs_payload=None):
    def handler(req: httpx.Request):
        u = str(req.url)
        counts[req.url.host + req.url.path] = counts.get(req.url.host + req.url.path, 0) + 1
        if req.url.path == "/2/users":
            counts["last_ids"] = req.url.params["ids"]
        if "algolia" in u:
            return httpx.Response(200, json=json.loads((FIX / "hn_item_tree.json").read_text()))
        if "/v0/item/" in u:
            return httpx.Response(200, json={"id": 42, "kids": [43]})
        if "/v0/user/veteran" in u:
            return httpx.Response(200, json={"id": "veteran", "karma": 9000, "created": 1300000000})
        if "/v0/user/" in u:
            return httpx.Response(200, json={"id": "newbie", "karma": 3, "created": 1760000000})
        if u.startswith("https://api.x.com/2/tweets/search/recent") and "from:" in req.url.params["query"]:
            return httpx.Response(200, json=labs_payload or {"meta": {"result_count": 0}})
        if u.startswith("https://api.x.com/2/tweets/search/recent"):
            return httpx.Response(200, json=json.loads((FIX / "x_search_recent.json").read_text()))
        if u.startswith("https://api.x.com/2/users"):
            ids = req.url.params["ids"].split(",")
            users = json.loads((FIX / "x_users.json").read_text())["data"]
            return httpx.Response(200, json={"data": [u for u in users if u["id"] in ids]})
        return httpx.Response(404)
    return httpx.MockTransport(handler)


def test_signal_run_stores_kept_posts_mood_and_receipt(store, monkeypatch):
    conn = store.conn
    tid = seed(conn)
    counts = {}
    mt = transport(counts)
    real = httpx.Client
    monkeypatch.setattr(run_signal.httpx, "Client", lambda **kw: real(transport=mt))
    monkeypatch.setattr(run_signal.x_search.httpx, "Client", lambda **kw: real(transport=mt))
    llm = Fake({"labels": [{"n": 1, "stance": "positive", "quote": "Recall went from 0.61 to 0.68"},
                           {"n": 2, "stance": "mixed", "quote": "71% vs 64% last release"},
                           {"n": 3, "stance": "neutral", "quote": ""}]})
    budget = Budget(0.0, 85.0)
    # The fixture posts are a day old; the voice filter judges account age against the real clock.
    out = run_signal.run(conn, llm, budget, "token", datetime.now(timezone.utc))
    assert out["x"] == "on" and out["kept"] == 3 and out["receipt"]["bait"] == 1
    rows = conn.execute("select source, author_handle, tier, stance from signal_posts where topic_id = %s "
                        "order by credibility desc", (tid,)).fetchall()
    assert {r[1] for r in rows} == {"AnthropicAI", "evals_eng", "veteran"}
    mood = conn.execute("select positive, mixed, neutral, kept, seen, sources from topic_mood where topic_id = %s",
                        (tid,)).fetchone()
    assert mood[3] == 3 and mood[4] == 2 + 3 and mood[5] == {"hn": 2, "x": 3}
    assert abs(sum(mood[:3]) - 1.0) < 0.01
    assert round(budget.spent, 3) == round(4 * 0.005 + 3 * 0.010, 3)

    assert counts["last_ids"] == "101,102,103,999"
    # Re-run: cached authors are not bought again (only the one X never returned is retried),
    # and rows upsert instead of duplicating.
    budget2 = Budget(0.0, 85.0)
    run_signal.run(conn, llm, budget2, "token", datetime.now(timezone.utc))
    assert counts["last_ids"] == "999"
    assert round(budget2.spent, 3) == round(4 * 0.005, 3)
    assert conn.execute("select count(*) from signal_posts").fetchone()[0] == 3
    assert conn.execute("select count(*) from signal_runs").fetchone()[0] == 2


def test_no_key_runs_free_sources_only(store, monkeypatch):
    conn = store.conn
    seed(conn)
    mt = transport({})
    real = httpx.Client
    monkeypatch.setattr(run_signal.httpx, "Client", lambda **kw: real(transport=mt))
    budget = Budget(0.0, 85.0)
    out = run_signal.run(conn, Fake({"labels": []}), budget, "", datetime.now(timezone.utc))
    assert out["x"] == "no key" and out["sources"] == {"hn": 2} and budget.spent == 0


def test_over_budget_skips_x(store, monkeypatch):
    conn = store.conn
    seed(conn)
    mt = transport({})
    real = httpx.Client
    monkeypatch.setattr(run_signal.httpx, "Client", lambda **kw: real(transport=mt))
    out = run_signal.run(conn, Fake({"labels": []}), Budget(84.9, 85.0), "token", datetime.now(timezone.utc))
    assert out["x"] == "over budget" and "x" not in out["sources"]


# Regressions from the PR 19 review.

def test_x_failure_mid_topic_still_records_spend_keeps_hn_and_stops_x(store, monkeypatch):
    conn = store.conn
    seed(conn)
    conn.execute("insert into topics (slug, name, source_count, heat_score) values ('t2', 'Other topic', 2, 50)")
    conn.commit()
    calls = {"search": 0}
    base = transport({})

    def handler(req):
        if req.url.path == "/2/users":
            return httpx.Response(401, text="nope")
        if req.url.path.endswith("/search/recent") and "from:" not in req.url.params["query"]:
            calls["search"] += 1
        return base.handle_request(req)

    real = httpx.Client
    mt = httpx.MockTransport(handler)
    monkeypatch.setattr(run_signal.httpx, "Client", lambda **kw: real(transport=mt))
    monkeypatch.setattr(run_signal.x_search.httpx, "Client", lambda **kw: real(transport=mt))
    run_id = conn.execute("insert into job_runs (job, started_at) values ('signal', now()) returning id").fetchone()[0]
    conn.commit()
    budget = Budget(0.0, 85.0)
    out = run_signal.run(conn, Fake({"labels": []}), budget, "token", datetime.now(timezone.utc), run_id)
    assert out["x"] == "error" and calls["search"] == 1           # no second paid search after the failure
    assert round(budget.spent, 3) == round(4 * 0.005, 3)           # the search was billed and recorded
    assert float(conn.execute("select cost_usd from job_runs where id = %s", (run_id,)).fetchone()[0]) == 0.02
    assert out["sources"].get("hn") == 2                           # HN voices kept for the topic


def test_llm_down_falls_back_to_word_list_and_keeps_mood(store, monkeypatch):
    conn = store.conn
    tid = seed(conn)
    mt = transport({})
    real = httpx.Client
    monkeypatch.setattr(run_signal.httpx, "Client", lambda **kw: real(transport=mt))
    calls = []

    class Down(Fake):
        def respond(self, prompt, **kw):
            calls.append(1)
            raise RuntimeError("LLM rate-limited after retries")
    conn.execute("insert into topics (slug, name, source_count, heat_score) values ('t2', 'Other', 2, 50)")
    conn.commit()
    out = run_signal.run(conn, Down(None), Budget(0.0, 85.0), "", datetime.now(timezone.utc))
    assert out["stance"] == "word list" and len(calls) == 1         # gave up after the first failure
    m = conn.execute("select positive + mixed + skeptical + neutral, kept from topic_mood where topic_id = %s",
                     (tid,)).fetchone()
    assert m[1] == 1 and abs(m[0] - 1) < 0.01                       # still a real mood, not zeros


def test_malformed_labels_do_not_crash(store, monkeypatch):
    conn = store.conn
    seed(conn)
    mt = transport({})
    real = httpx.Client
    monkeypatch.setattr(run_signal.httpx, "Client", lambda **kw: real(transport=mt))
    out = run_signal.run(conn, Fake({"labels": 5}), Budget(0.0, 85.0), "", datetime.now(timezone.utc))
    assert out["kept"] == 1


# From the labs: official company posts, stored before the per-topic work.

def test_lab_posts_are_stored_with_company_and_filtered(store, monkeypatch):
    conn = store.conn
    seed(conn)
    payload = {"data": [
        {"id": "9001", "author_id": "103", "created_at": "2026-12-12T06:00:00.000Z",
         "text": "Introducing a new model family with longer context and lower prices. Details: https://t.co/x",
         "entities": {"urls": [{"expanded_url": "https://www.anthropic.com/news/x"}]},
         "public_metrics": {"like_count": 5000, "retweet_count": 900, "quote_count": 100, "reply_count": 300}},
        {"id": "9002", "author_id": "103", "created_at": "2026-12-12T07:00:00.000Z", "text": "🎉 https://t.co/y",
         "public_metrics": {}},
        {"id": "9003", "author_id": "101", "created_at": "2026-12-12T07:00:00.000Z",
         "text": "Not an official account, so this must never land in the labs lane at all.", "public_metrics": {}},
    ]}
    mt = transport({}, payload)
    real = httpx.Client
    monkeypatch.setattr(run_signal.httpx, "Client", lambda **kw: real(transport=mt))
    monkeypatch.setattr(run_signal.x_search.httpx, "Client", lambda **kw: real(transport=mt))
    out = run_signal.run(conn, Fake({"labels": []}), Budget(0.0, 85.0), "token", datetime.now(timezone.utc))
    assert out["labs"] == 1
    row = conn.execute("select company, handle, url, likes, reposts, links from lab_posts").fetchall()
    assert row == [("Anthropic", "AnthropicAI", "https://x.com/AnthropicAI/status/9001", 5000, 1000,
                    ["https://www.anthropic.com/news/x"])]
    # Re-run upserts instead of duplicating.
    run_signal.run(conn, Fake({"labels": []}), Budget(0.0, 85.0), "token", datetime.now(timezone.utc))
    assert conn.execute("select count(*) from lab_posts").fetchone()[0] == 1


def test_labs_skipped_without_key_or_budget(store, monkeypatch):
    conn = store.conn
    seed(conn)
    mt = transport({})
    real = httpx.Client
    monkeypatch.setattr(run_signal.httpx, "Client", lambda **kw: real(transport=mt))
    assert run_signal.run(conn, Fake({"labels": []}), Budget(0.0, 85.0), "", datetime.now(timezone.utc))["labs"] == 0
    assert run_signal.run(conn, Fake({"labels": []}), Budget(84.9, 85.0), "token", datetime.now(timezone.utc))["labs"] == 0
