"""Rank step: score every recently active, visible topic by importance and store it (jobs/importance.py).

Runs after clustering and LLM naming in the trends job, so the score reads the final name and one-liner.
Topics with no item in the last LOOKBACK_DAYS drop to 0. The backtest (scripts/importance_backtest.py)
uses the same loader with an as-of time and that day's heat snapshot.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta

from . import importance
from .models import Item

LOOKBACK_DAYS = 4
ITEM_COLS = ("source", "external_id", "url", "title", "body", "author", "likes", "reposts", "comments", "score", "stars",
             "posted_at", "fetched_at")


def load(conn, at: datetime, snapshot_heat: bool = False) -> tuple[list[dict], dict[int, list[Item]], dict[int, float]]:
    """Visible, non-hidden topics that are hot now (heat > 0, which covers repos and models trending
    today) or had a post or thread in the lookback window as of `at`, their items and the
    summed credibility of distinct voices the Signal kept for them in the last 3 days.
    snapshot_heat=True reads heat from the latest snapshot before `at` (backtests); otherwise today's."""
    since = at - timedelta(days=LOOKBACK_DAYS)
    if snapshot_heat:
        heat_sql = ("(select s.heat_score from snapshots s where s.topic_id = t.id and s.taken_at <= %(at)s "
                    "order by s.taken_at desc limit 1)")
        # Two-source rule as of `at`, recounted from the items stored before then.
        visible_sql = ("(select count(distinct i.source) from topic_items ti join items i on i.id = ti.item_id "
                       "where ti.topic_id = t.id and coalesce(i.posted_at, i.fetched_at) <= %(at)s) >= 2")
    else:
        heat_sql, visible_sql = "t.heat_score", "t.source_count >= 2"      # the rule the app applies
    with conn.cursor() as cur:
        cur.execute(f"""
            select id, name, one_liner, first_seen, heat from (
              select t.id, t.name, t.one_liner, t.first_seen, coalesce({heat_sql}, 0) as heat
              from topics t
              where not coalesce(t.hidden, false) and t.first_seen <= %(at)s and {visible_sql}) x
            where heat > 0 or exists (select 1 from topic_items ti join items i on i.id = ti.item_id
                                      where ti.topic_id = x.id and i.source not in ('github', 'hf')
                                        and coalesce(i.posted_at, i.fetched_at) between %(since)s and %(at)s)
        """, {"at": at, "since": since})
        topics = [dict(zip(("id", "name", "one_liner", "first_seen", "heat"), r)) for r in cur.fetchall()]
        ids = [t["id"] for t in topics]
        cur.execute(f"""select ti.topic_id, {', '.join('i.' + c for c in ITEM_COLS)}
                        from topic_items ti join items i on i.id = ti.item_id
                        where ti.topic_id = any(%s) and coalesce(i.posted_at, i.fetched_at) <= %s
                          and (coalesce(i.posted_at, i.fetched_at) >= %s or i.source in ('github', 'hf'))""",
                    (ids, at, at - timedelta(days=8)))
        items: dict[int, list[Item]] = {}
        for r in cur.fetchall():
            items.setdefault(r[0], []).append(Item(**dict(zip(ITEM_COLS, r[1:]))))
        cur.execute("""select topic_id, sum(c) from (
                         select distinct on (topic_id, source, author_handle) topic_id, credibility as c
                         from signal_posts where topic_id = any(%s) and captured_at <= %s
                           and captured_at >= %s order by topic_id, source, author_handle, credibility desc) x
                       group by topic_id""", (ids, at, at - timedelta(days=3)))
        voices = {r[0]: float(r[1] or 0) for r in cur.fetchall()}
    conn.commit()
    return topics, items, voices


def score(topics: list[dict], items: dict[int, list[Item]], voices: dict[int, float], at: datetime) -> list[dict]:
    """Importance for each topic that has items, highest first."""
    out = []
    for t in topics:
        its = items.get(t["id"], [])
        if not its:
            continue
        value, parts = importance.compute(its, t["name"], t["one_liner"], t["heat"], t["first_seen"], at,
                                          voices.get(t["id"], 0.0))
        out.append({**t, "importance": value, "parts": parts})
    return sorted(out, key=lambda x: -x["importance"])


def run(conn, now: datetime) -> dict:
    """Score and store. Returns counts for the job log."""
    rows = score(*load(conn, now), now)
    with conn.transaction(), conn.cursor() as cur:
        cur.executemany(
            "update topics set importance=%s, must_know=%s, importance_parts=%s, importance_at=%s where id=%s",
            [(r["importance"], r["parts"].must_know,
              json.dumps({**r["parts"].as_json(), "why": importance.why(r["parts"])}), now, r["id"]) for r in rows])
        cur.execute("update topics set importance=0, must_know=false, importance_parts=null, importance_at=%s "
                    "where (importance > 0 or importance_parts is not null) and not (id = any(%s))",
                    (now, [r["id"] for r in rows]))
        # Every scored topic gets a point in its history, even if clustering didn't touch it this run.
        cur.executemany("insert into snapshots (topic_id, taken_at, heat_score, importance) values (%s, %s, %s, %s) "
                        "on conflict (topic_id, taken_at) do update set importance = excluded.importance",
                        [(r["id"], now, r["heat"], r["importance"]) for r in rows])
    return {"ranked": len(rows), "must_know": sum(r["parts"].must_know for r in rows)}
