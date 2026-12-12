"""The rank step scores recent visible topics and stores importance, must-know and the reasons."""
from datetime import datetime, timedelta, timezone

import pytest

from jobs import rank
from jobs.tests.test_postgres_store import DSN, store  # noqa

pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")


def test_rank_run_stores_importance(store):
    conn = store.conn
    now = datetime.now(timezone.utc)

    def topic(slug, name, one, heat, items, age_h=6, importance=0):
        seen = now - timedelta(hours=age_h)
        tid = conn.execute("insert into topics (slug, name, one_liner, source_count, heat_score, first_seen, importance) "
                           "values (%s, %s, %s, 2, %s, %s, %s) returning id",
                           (slug, name, one, heat, seen, importance)).fetchone()[0]
        conn.execute("insert into snapshots (topic_id, taken_at, heat_score) values (%s, %s, %s)", (tid, now, heat))
        for src, url, title, comments in items:
            iid = conn.execute("insert into items (source, external_id, url, title, comments, posted_at, fetched_at) "
                               "values (%s, %s, %s, %s, %s, %s, %s) returning id",
                               (src, url, url, title, comments, seen, seen)).fetchone()[0]
            conn.execute("insert into topic_items values (%s, %s)", (tid, iid))
        return tid

    gpt = topic("gpt", "GPT-6.3 Astra", "OpenAI releases GPT-6.3 Astra", 60,
                [("rss", "https://openai.com/index/gpt-6-3", "Introducing GPT-6.3", None),
                 ("hn", "https://news.ycombinator.com/item?id=2", "GPT-6.3", 600)])
    meme = topic("meme", "AI sandwich rater", "A joke app", 90,
                 [("hn", "https://news.ycombinator.com/item?id=1", "sandwich", 40), ("reddit", "https://reddit.com/r/x/1", "lol", 30)])
    old = topic("old", "Old news", "Something from last week", 0,
                [("hn", "https://news.ycombinator.com/item?id=3", "old", 500), ("reddit", "https://reddit.com/r/x/3", "old", 300)],
                age_h=24 * 7, importance=40)
    repo = topic("repo", "Trending model", "A model trending on Hugging Face", 88,
                  [("github", "https://github.com/a/b", "a/b", 3), ("hf", "https://huggingface.co/a/b", "a/b", None)],
                  age_h=24 * 9)                         # only sticky items, posted long ago, but hot today
    conn.commit()

    out = rank.run(conn, now)
    assert out == {"ranked": 3, "must_know": 1}
    rows = {r[0]: r[1:] for r in conn.execute("select id, importance, must_know, importance_parts from topics")}
    assert rows[gpt][0] > rows[meme][0] > 0 and rows[gpt][1] and not rows[meme][1]
    assert rows[gpt][2]["why"][0] == "Official OpenAI news" and rows[gpt][2]["event_type"] == "launch"
    assert rows[old][0] == 0
    assert rows[repo][0] > 0                                    # no activity in the lookback window
    snap = conn.execute("select importance from snapshots where topic_id = %s", (gpt,)).fetchone()[0]
    assert snap == pytest.approx(rows[gpt][0])
