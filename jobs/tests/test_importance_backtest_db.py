"""The backtest script rebuilds a past day from the DB and ranks it (read-only)."""
import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from jobs.tests.test_postgres_store import DSN, store  # noqa

pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")
spec = importlib.util.spec_from_file_location("bt", Path(__file__).resolve().parents[2] / "scripts/importance_backtest.py")
bt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bt)


def test_backtest_ranks_a_past_day(store):
    conn = store.conn
    at = datetime.now(timezone.utc) - timedelta(hours=1)
    old = at - timedelta(hours=10)

    def topic(slug, name, one, heat, items):
        tid = conn.execute("insert into topics (slug, name, one_liner, source_count, heat_score, first_seen) "
                           "values (%s, %s, %s, 2, %s, %s) returning id", (slug, name, one, heat, old)).fetchone()[0]
        conn.execute("insert into snapshots (topic_id, taken_at, heat_score) values (%s, %s, %s)", (tid, old, heat))
        for src, url, title, comments in items:
            iid = conn.execute("insert into items (source, external_id, url, title, comments, posted_at, fetched_at) "
                               "values (%s, %s, %s, %s, %s, %s, %s) returning id",
                               (src, url, url, title, comments, old, old)).fetchone()[0]
            conn.execute("insert into topic_items values (%s, %s)", (tid, iid))
        return tid

    topic("meme", "AI sandwich rater", "A joke app", 90, [("hn", "https://news.ycombinator.com/item?id=1", "sandwich", 40),
                                                          ("reddit", "https://reddit.com/r/x/1", "lol", 30)])
    topic("gpt", "GPT-6.3 Astra", "OpenAI releases GPT-6.3 Astra", 60,
          [("rss", "https://openai.com/index/gpt-6-3", "Introducing GPT-6.3", None),
           ("hn", "https://news.ycombinator.com/item?id=2", "GPT-6.3", 600)])
    topic("future", "Not yet seen", "", 99, [])          # no items before `at`: skipped
    conn.commit()
    rows = bt.day_ranking(conn, at, 10)
    assert [r["name"] for r in rows] == ["GPT-6.3 Astra", "AI sandwich rater"]
    assert rows[0]["heat_rank"] == 2 and rows[0]["parts"].must_know
    md = bt.render(at, rows)
    assert "GPT-6.3 Astra ⭐" in md and "2 (▲1)" in md
