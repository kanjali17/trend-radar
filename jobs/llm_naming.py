"""LLM topic naming: human names and one-liners for visible topics (spec §5: one cheap LLM call).

Runs as a post-pass after the cluster+score step has been saved, so the rule-based namer in
naming.py stays the fallback: with no key, an invalid reply, or a spent budget, nothing changes.

Which topics: visible (two sources, or an official lab post), not hidden, not yet LLM-named, in Radar order (importance, then heat), at most
`cap` LLM calls per run (a retry costs a call). A topic the LLM names is marked `llm_named` so it
is not re-named on later runs; a topic the LLM calls irrelevant (`relevant: false`) is hidden.
"""
from __future__ import annotations

import logging
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Callable

from pydantic import BaseModel, field_validator, model_validator

from .budget import Budget
from .models import CATEGORIES
from .xai import parse_json, render

log = logging.getLogger(__name__)
PROMPT = Path(__file__).parent / "prompts" / "name_topic.md"
MAX_CALLS = int(os.environ.get("NAMING_MAX_CALLS", "15"))
MAX_TRIES = 2            # give up on a topic after this many failed attempts
MAX_NAME_WORDS = 5
MAX_ONE_LINER = 90
ITEMS_PER_TOPIC = 8
_CATS = {c.lower(): c for c in CATEGORIES}


def _squash(text: str) -> str:
    return " ".join(str(text).split())


class NameOut(BaseModel):
    name: str
    one_liner: str
    category: str
    relevant: bool = True

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = _squash(v).strip("\"'`").rstrip(".,;:!?-–— ").strip()
        if not v or len(v.split()) > MAX_NAME_WORDS:
            raise ValueError(f"name must be 1-{MAX_NAME_WORDS} words")
        return v

    @field_validator("one_liner")
    @classmethod
    def _one_liner(cls, v: str) -> str:
        v = _squash(v)
        if not v:
            raise ValueError("one_liner is empty")
        if len(v) > MAX_ONE_LINER:
            raise ValueError(f"one_liner is {len(v)} chars; the limit is {MAX_ONE_LINER}")
        if v.endswith(("…", "...")):
            raise ValueError("one_liner looks cut off")
        return v

    @field_validator("category")
    @classmethod
    def _category(cls, v: str) -> str:
        cat = _CATS.get(_squash(v).lower())
        if cat is None:
            raise ValueError(f"category must be one of {', '.join(CATEGORIES)}")
        return cat

    @model_validator(mode="after")
    def _no_repeat(self):
        lead = re.sub(r"^[^a-z0-9]+", "", self.one_liner.lower())
        if lead.startswith(self.name.lower()):
            raise ValueError("one_liner must not start with or repeat the name")
        return self


def parse_name(raw) -> NameOut:
    if not isinstance(raw, dict):
        raise ValueError("reply is not a JSON object")
    return NameOut.model_validate(raw)


def items_block(rows: list[tuple[str, str | None, str | None]]) -> str:
    lines = []
    for n, (source, title, body) in enumerate(rows[:ITEMS_PER_TOPIC], 1):
        lines.append(f"{n}. [{source}] {_squash(title or '')[:200]}")
        if body and body.strip():
            lines.append(f"   {_squash(body)[:300]}")
    return "\n".join(lines)


def name_one(llm, budget: Budget, label: str, rule_name: str, rows, calls_left: int
             ) -> tuple[NameOut | None, int]:
    """Ask for a name; one retry with the validation error. Returns (result or None, calls used)."""
    prompt = render(PROMPT.read_text(), rule_name=rule_name, items=items_block(rows),
                    categories=", ".join(CATEGORIES))
    used, error = 0, None
    for _ in range(2):
        if used >= calls_left or not budget.can_spend(0.005):
            break
        ask = prompt if error is None else (
            f"{prompt}\n\nYour last reply was rejected: {error}. Reply with corrected JSON only.")
        res = llm.respond(ask, max_output_tokens=400)
        used += 1
        budget.record(f"name:{label}", res.cost_usd)
        try:
            return parse_name(parse_json(res.text)), used
        except ValueError as exc:      # includes JSON decode and pydantic validation errors
            error = str(exc).replace("\n", " ")[:200]
            log.warning("naming reply invalid for %s: %s", label, error)
    return None, used


# ------------------------------------------------------------------ store access

Pending = tuple[int, str, str, list]       # topic id, slug, rule name, item rows


def _is_postgres(store) -> bool:
    return hasattr(store, "conn")


def pending(store, limit: int) -> list[Pending]:
    if _is_postgres(store):
        with store.conn.cursor() as cur:
            cur.execute(
                "select id, slug, name from topics where visible and not hidden "
                "and llm_named_at is null and naming_tries < %s order by importance desc nulls last, heat_score desc nulls last limit %s",
                (MAX_TRIES, limit))
            topics = cur.fetchall()
            out = []
            for tid, slug, name in topics:
                cur.execute(
                    "select i.source, i.title, i.body from topic_items ti join items i on i.id = ti.item_id "
                    "where ti.topic_id = %s order by greatest(coalesce(i.score,0), coalesce(i.stars,0), "
                    "coalesce(i.likes,0)) desc limit %s", (tid, ITEMS_PER_TOPIC))
                out.append((tid, slug, name, list(cur.fetchall())))
        store.conn.commit()
        return out
    topics = sorted((t for t in store.topics.values()
                     if t.visible and not t.hidden and not t.llm_named and t.naming_tries < MAX_TRIES),
                    key=lambda t: (-t.importance, -t.heat_score))[:limit]
    out = []
    for t in topics:
        its = [store.items[iid] for tid, iid in store.topic_items if tid == t.id]
        its.sort(key=lambda i: -max(i.score or 0, i.stars or 0, i.likes or 0))
        out.append((t.id, t.slug, t.name, [(i.source, i.title, i.body) for i in its[:ITEMS_PER_TOPIC]]))
    return out


def save_named(store, tid: int, out: NameOut, now: datetime) -> None:
    if _is_postgres(store):
        with store.conn.cursor() as cur:
            cur.execute(
                "update topics set name=%s, one_liner=%s, category=%s, hidden=%s, llm_named_at=%s, "
                "naming_tries=0 where id=%s", (out.name, out.one_liner, out.category, not out.relevant, now, tid))
        store.conn.commit()
        return
    t = store.topics[tid]
    t.name, t.one_liner, t.category = out.name, out.one_liner, out.category
    t.hidden, t.llm_named, t.naming_tries = not out.relevant, True, 0


def save_failed(store, tid: int) -> None:
    if _is_postgres(store):
        with store.conn.cursor() as cur:
            cur.execute("update topics set naming_tries = naming_tries + 1 where id=%s", (tid,))
        store.conn.commit()
        return
    store.topics[tid].naming_tries += 1


def run(store, llm, budget: Budget, now: datetime, cap: int | None = None,
        on_result: Callable[[int, NameOut], None] | None = None) -> dict:
    """Name up to `cap` LLM calls' worth of topics. Never raises for LLM trouble."""
    cap = MAX_CALLS if cap is None else cap
    result = {"named": 0, "hidden": 0, "failed": 0, "calls": 0, "skipped": None}
    if llm is None or not getattr(llm, "enabled", False):
        result["skipped"] = "no LLM key"
        return result
    errors = 0
    for tid, slug, rule_name, rows in pending(store, cap):
        left = cap - result["calls"]
        if left <= 0 or not budget.can_spend(0.005):
            break
        try:
            out, used = name_one(llm, budget, slug, rule_name, rows, left)
        except Exception as exc:       # network / rate limit: leave the topic for the next run
            log.warning("naming call failed for %s: %s", slug, exc)
            result["calls"] += 1
            errors += 1
            if errors >= 2 or "rate-limited" in str(exc):
                break
            continue
        result["calls"] += used
        if out is None and used == 0:      # budget stopped us before any call: not the topic's fault
            break
        if out is None:
            save_failed(store, tid)
            result["failed"] += 1
            continue
        save_named(store, tid, out, now)
        result["named"] += 1
        result["hidden"] += 0 if out.relevant else 1
        log.info("named %s -> %r (%s)%s", slug, out.name, out.category, "" if out.relevant else " HIDDEN")
        if on_result:
            on_result(tid, out)
    result["cost_usd"] = round(budget.spent, 4)
    return result
