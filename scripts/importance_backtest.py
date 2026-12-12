"""Backtest the importance score on stored days: heat order vs importance order, side by side.

    python scripts/importance_backtest.py --days 4 --top 20

Read-only. For each of the last N days at 15:00 UTC it rebuilds what the Radar knew then (items posted
before that time, the latest heat snapshot, credible voices captured before then), scores every visible
topic and prints both rankings as Markdown (also to $GITHUB_STEP_SUMMARY when set).

Approximate, not exact: topic names, comment and point counts are today's values (the DB keeps only the
latest), so a past day sees slightly more discussion than it had. Heat comes from that day's snapshot.
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jobs import importance  # noqa: E402
from jobs.models import Item  # noqa: E402

ITEM_COLS = ("source", "external_id", "url", "title", "body", "author", "likes", "reposts", "comments", "score", "stars",
             "posted_at", "fetched_at")


def day_ranking(conn, at: datetime, top: int) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute("""
            select t.id, t.name, t.one_liner, t.first_seen,
                   (select s.heat_score from snapshots s where s.topic_id = t.id and s.taken_at <= %s
                    order by s.taken_at desc limit 1) as heat
            from topics t
            where not t.hidden and t.first_seen <= %s
              and (select count(distinct i.source) from topic_items ti join items i on i.id = ti.item_id
                   where ti.topic_id = t.id and coalesce(i.posted_at, i.fetched_at) <= %s) >= 2
        """, (at, at, at))
        topics = [dict(zip(("id", "name", "one_liner", "first_seen", "heat"), r)) for r in cur.fetchall()]
        topics = [t for t in topics if (t["heat"] or 0) > 0]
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
    out = []
    for t in topics:
        its = items.get(t["id"], [])
        if not its:
            continue
        value, parts = importance.compute(its, t["name"], t["one_liner"], t["heat"], t["first_seen"], at,
                                          voices.get(t["id"], 0.0))
        out.append({**t, "importance": value, "parts": parts})
    by_heat = sorted(out, key=lambda x: -x["heat"])
    for i, x in enumerate(by_heat, 1):
        x["heat_rank"] = i
    return sorted(out, key=lambda x: -x["importance"])[:top]


def render(at: datetime, rows: list[dict]) -> str:
    lines = [f"### {at:%a %b %d} (as of {at:%H:%M} UTC)", "",
             "| # | was (heat) | Topic | Importance | Heat | Type | Why |", "|---|---|---|---|---|---|---|"]
    for i, x in enumerate(rows, 1):
        p = x["parts"]
        move = x["heat_rank"] - i
        arrow = f"{x['heat_rank']} (▲{move})" if move > 0 else f"{x['heat_rank']} (▼{-move})" if move < 0 else str(x["heat_rank"])
        why = ", ".join(importance.why(p)) or "-"
        mk = " ⭐" if p.must_know else ""
        lines.append(f"| {i} | {arrow} | {x['name'][:60]}{mk} | {x['importance']:.0f} | {x['heat']:.0f} | "
                     f"{p.event_type} | {why} |")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=4)
    ap.add_argument("--top", type=int, default=20)
    ap.add_argument("--hour", type=int, default=15)
    args = ap.parse_args()
    dsn = os.environ.get("SUPABASE_DB_URL")
    if not dsn:
        print("SUPABASE_DB_URL is not set", file=sys.stderr)
        return 2
    now = datetime.now(timezone.utc)
    report = ["## Importance backtest", "",
              "_Approximate: names and comment counts are today's values; heat is from each day's snapshot._", ""]
    with psycopg.connect(dsn, prepare_threshold=None) as conn:
        for d in range(args.days - 1, -1, -1):
            at = (now - timedelta(days=d)).replace(hour=args.hour, minute=0, second=0, microsecond=0)
            if at > now:
                at = now
            report.append(render(at, day_ranking(conn, at, args.top)))
    text = "\n".join(report)
    print(text)
    if (path := os.environ.get("GITHUB_STEP_SUMMARY")):
        Path(path).write_text(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
