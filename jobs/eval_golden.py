"""Golden-set eval: does the feed's top 10 contain the stories a builder would be worse off missing?

Compares two orderings of the same visible topics on stored days (jobs/tests/fixtures/stored_days.json):
heat (the Radar today) and importance (jobs/importance.py). Golden stories are picked by hand from each
day's raw items (jobs/tests/fixtures/golden_days.json). Run `python -m jobs.eval_golden` for the table.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from . import importance
from .models import Item

FIXTURES = Path(__file__).resolve().parent / "tests" / "fixtures"
TOP = 10


def _item(d: dict) -> Item:
    d = dict(d)
    for k in ("posted_at", "fetched_at"):
        if d.get(k):
            d[k] = datetime.fromisoformat(d[k])
    return Item(**d)


def rankings(day: dict) -> tuple[list[int], list[int], dict[int, float]]:
    """(ids by heat as the Radar lists them, ids by importance, importance by id)."""
    at = datetime.fromisoformat(day["at"])
    scores = {}
    for t in day["topics"]:
        items = [_item(i) for i in t["items"]]
        if not items:
            continue
        first = datetime.fromisoformat(t["first_seen"]) if t.get("first_seen") else None
        scores[t["id"]], _ = importance.compute(items, t["name"], t["one_liner"], t["heat"], first, at, t.get("voices", 0.0))
    by_heat = [t["id"] for t in sorted(day["topics"], key=lambda t: -(t["heat"] or 0)) if (t["heat"] or 0) > 0]
    by_imp = sorted(scores, key=lambda i: -scores[i])
    return by_heat, by_imp, scores


def evaluate(days: list[dict], golden: dict) -> list[dict]:
    rows = []
    for day in days:
        key = day["at"][:10]
        stories = golden.get(key)
        if not stories:
            continue
        visible_ids = {t["id"] for t in day["topics"]}
        by_heat, by_imp, _ = rankings(day)
        top_h, top_i = set(by_heat[:TOP]), set(by_imp[:TOP])
        vis = [s for s in stories if visible_ids & set(s["topics"])]
        found_h = [s["story"] for s in vis if top_h & set(s["topics"])]
        found_i = [s["story"] for s in vis if top_i & set(s["topics"])]
        rows.append({"day": key, "heat_live": bool(by_heat), "golden": len(stories), "visible": len(vis), "heat": len(found_h),
                     "importance": len(found_i),
                     "missed_by_importance": [s["story"] for s in vis if not top_i & set(s["topics"])],
                     "not_visible": [s["story"] for s in stories if s not in vis]})
    return rows


def load() -> tuple[list[dict], dict]:
    days = json.loads((FIXTURES / "stored_days.json").read_text())
    golden = {k: v for k, v in json.loads((FIXTURES / "golden_days.json").read_text()).items() if not k.startswith("_")}
    return days, golden


def table(rows: list[dict]) -> str:
    out = ["| Day | Golden stories | Visible (2+ sources) | Heat top 10 | Importance top 10 |", "|---|---|---|---|---|"]
    for r in rows:
        out.append(f"| {r['day']} | {r['golden']} | {r['visible']} | {r['heat']}/{r['visible']} | "
                   f"{r['importance']}/{r['visible']} |")
    return "\n".join(out)


if __name__ == "__main__":
    rows = evaluate(*load())
    print(table(rows))
    for r in rows:
        print(f"\n{r['day']}: missed by importance: {r['missed_by_importance']}\n  not visible: {r['not_visible']}")
