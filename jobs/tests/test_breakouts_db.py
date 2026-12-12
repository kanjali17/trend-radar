import json
import logging
from datetime import datetime, timedelta, timezone

import pytest

from jobs import claimcheck, run_breakouts
from jobs.embed import HashEmbedder
from jobs.fetchers.x_breakouts import parse as parse_x
from jobs.tests.test_postgres_store import DSN, store  # noqa
from jobs.tests.test_paid_db import FakeXAI, mock_client

pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")

def test_post_seen_before_utc_midnight_updates_instead_of_reinserting(store, monkeypatch, caplog):
    now = datetime.now(timezone.utc)
    payload = {"data": [{"id": "190", "author_id": "7", "text": "We trained a 3B model https://github.com/small/model",
        "created_at": (now - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
        "public_metrics": {"like_count": 4200, "retweet_count": 300, "quote_count": 0, "reply_count": 100},
        "entities": {"urls": [{"expanded_url": "https://github.com/small/model"}]}}],
        "includes": {"users": [{"id": "7", "username": "small_dev", "public_metrics": {"followers_count": 1800}}]}}
    cc = json.dumps({"claim_summary": "A 3B model", "verdict": "checks_out",
        "claim_rows": [{"claim": "3B", "finding": "README says 3B", "status": "ok", "source_ids": [2]}]})
    calls = []
    class Counting(FakeXAI):
        def respond(self, prompt, **kw):
            calls.append(1); return super().respond(prompt, **kw)
    monkeypatch.setenv("SUPABASE_DB_URL", DSN); monkeypatch.setenv("X_API_BEARER_TOKEN", "t"); monkeypatch.setenv("X_BREAKOUTS", "1")
    monkeypatch.setattr(run_breakouts, "fetch_x", lambda b, n: (parse_x(payload), 0.015))
    monkeypatch.setattr(run_breakouts, "pick_llm", lambda: Counting(cc))
    monkeypatch.setattr(run_breakouts, "fetch_hn_breakouts", lambda c, n: ([], {}))
    monkeypatch.setattr(claimcheck, "http_client", mock_client)
    import jobs.embed
    monkeypatch.setattr(jobs.embed, "MiniLMEmbedder", lambda cache_dir=None: HashEmbedder())
    store.conn.execute("truncate breakouts restart identity cascade"); store.conn.commit()
    assert run_breakouts.main() == 0
    # same post was detected before UTC midnight (still inside its 24h candidate window)
    store.conn.execute("update breakouts set detected_at = date_trunc('day', now()) - interval '1 hour'"); store.conn.commit()
    n0 = len(calls)
    with caplog.at_level(logging.ERROR):
        assert run_breakouts.main() == 0
    assert len(calls) == n0
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]
    assert store.conn.execute("select count(*), max(jsonb_array_length(hourly_engagement)) from breakouts").fetchone() == (1, 2)
