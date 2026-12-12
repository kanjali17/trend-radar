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
from jobs import importance, rank  # noqa: E402

def day_ranking(conn, at: datetime, top: int) -> list[dict]:
    topics, items, voices = rank.load(conn, at, snapshot_heat=True)
    out = rank.score(topics, items, voices, at)
    for x in out:
        x["items"] = items.get(x["id"], [])
    out = [x for x in out if (x["heat"] or 0) > 0 or x["importance"] > 0]
    by_heat = sorted(out, key=lambda x: -(x["heat"] or 0))
    for i, x in enumerate(by_heat, 1):
        x["heat_rank"] = i
    return out[:top]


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


def detail(rows: list[dict], n: int, match: str) -> str:
    """Inputs behind the top n rows (and any whose name contains `match`), for tuning."""
    lines = []
    for i, x in enumerate(rows, 1):
        if i > n and not (match and match.lower() in x["name"].lower()):
            continue
        p = x["parts"].as_json()
        lines += [f"<details><summary>#{i} {x['name']} ({x['importance']:.0f})</summary>", "",
                  f"- one-liner: {x['one_liner']}", f"- parts: {p}"]
        for it in sorted(x["items"], key=lambda it: -((it.score or 0) + (it.comments or 0) + (it.stars or 0)))[:8]:
            lines.append(f"- {it.source} · {(it.title or '')[:90]} · {it.url} · pts {it.score} · cmt {it.comments} · "
                         f"stars {it.stars} · posted {it.posted_at:%m-%d %H:%M}" if it.posted_at else
                         f"- {it.source} · {(it.title or '')[:90]} · {it.url}")
        lines += ["", "</details>", ""]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=4)
    ap.add_argument("--top", type=int, default=20)
    ap.add_argument("--hour", type=int, default=15)
    ap.add_argument("--detail", type=int, default=0, help="show the inputs behind the top N rows")
    ap.add_argument("--match", default="", help="also show inputs for topics whose name contains this")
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
            rows = day_ranking(conn, at, max(args.top, 60 if args.match else 0))
            report.append(render(at, rows[:args.top]))
            if args.detail or args.match:
                report.append(detail(rows, args.detail, args.match))
    text = "\n".join(report)
    print(text)
    if (path := os.environ.get("GITHUB_STEP_SUMMARY")):
        Path(path).write_text(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
