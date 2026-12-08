"""Breakout posts job: X API search -> breakout ratio -> claim check -> DB.

    python -m jobs.run_breakouts
Needs X_API_BEARER_TOKEN (and XAI_API_KEY for claim checks).
"""
from __future__ import annotations

import json
import logging
import os
import statistics
import sys
from datetime import datetime, timedelta, timezone

from . import claimcheck, score
from .budget import Budget, month_start, monthly_budget
from .config import Settings
from .fetchers.x_breakouts import MAX_RESULTS, PRICE_POST, PRICE_USER, fetch_x
from .models import Item
from .store import ITEM_FIELDS, PostgresStore
from .xai import XAI

log = logging.getLogger("run_breakouts")
MIN_LIKES = int(os.environ.get("BREAKOUT_MIN_LIKES", "1000"))
PER_DAY = 10


def load_x_items(conn, since: datetime) -> list[Item]:
    with conn.cursor() as cur:
        cur.execute(f"select id, {', '.join(ITEM_FIELDS)} from items where source = 'x' and posted_at >= %s", (since,))
        out = []
        for r in cur.fetchall():
            it = Item(**dict(zip(ITEM_FIELDS, r[1:])))
            it.id = r[0]
            out.append(it)
    return out


def author_medians(items: list[Item]) -> dict[tuple[str, int], float]:
    """Median engagement of each author's *other* stored posts (free: no extra API reads)."""
    by_author: dict[str, list[Item]] = {}
    for it in items:
        by_author.setdefault(it.author or "", []).append(it)
    out = {}
    for author, posts in by_author.items():
        for it in posts:
            others = [score.engagement_total(p) for p in posts if p.id != it.id]
            if others:
                out[(author, it.id)] = statistics.median(others)
    return out


def link_topic(conn, embedder, text: str, threshold: float) -> int | None:
    vec = embedder.embed([text])[0]
    with conn.cursor() as cur:
        cur.execute("select id, 1 - (centroid <=> %s) as sim from topics where source_count >= 2 and centroid is not null "
                    "order by centroid <=> %s limit 1", (vec, vec))
        row = cur.fetchone()
    return row[0] if row and row[1] >= threshold else None


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = Settings()
    bearer = os.environ.get("X_API_BEARER_TOKEN", "")
    if not bearer:
        log.warning("X_API_BEARER_TOKEN not set; skipping breakouts")
        return 0
    if not settings.db_url:
        log.error("SUPABASE_DB_URL is not set")
        return 2
    store = PostgresStore(settings.db_url)
    conn = store.conn
    now = datetime.now(timezone.utc)
    run_id = store.start_job("breakouts", now)
    budget = Budget(store.month_to_date_cost(month_start(now)), monthly_budget(),
                    run_cap=float(os.environ.get("BREAKOUT_RUN_CAP_USD", "1.0")))
    xai = XAI()
    created = updated = 0
    try:
        est = MAX_RESULTS * (PRICE_POST + PRICE_USER)
        if not budget.can_spend(est):
            store.finish_job(run_id, True, 0, "skipped: budget", 0.0)
            return 0
        items, cost = fetch_x(bearer, now)
        budget.record("x_api_search", cost)
        store.upsert_items(items, now)

        recent = load_x_items(conn, now - timedelta(days=30))
        medians = author_medians(recent)
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        with conn.cursor() as cur:
            cur.execute("select b.item_id, b.id, b.hourly_engagement from breakouts b where b.detected_at >= %s", (day_start,))
            today = {r[0]: (r[1], r[2] or []) for r in cur.fetchall()}
        conn.commit()

        candidates = []
        for it in recent:
            if not it.posted_at or it.posted_at < now - timedelta(hours=24) or (it.likes or 0) < MIN_LIKES:
                continue
            ratio = score.breakout_ratio(score.engagement_first_6h(it, now), it.author_followers,
                                         medians.get((it.author or "", it.id)))
            candidates.append((ratio, it))
        candidates.sort(key=lambda c: -c[0])

        embedder = None
        client = claimcheck.http_client()
        for ratio, it in candidates:
            eng = score.engagement_total(it)
            if it.id in today:
                bid, hourly = today[it.id]
                with conn.transaction(), conn.cursor() as cur:
                    cur.execute("update breakouts set breakout_ratio = %s, hourly_engagement = %s where id = %s",
                                (ratio, json.dumps((hourly + [eng])[-24:]), bid))
                conn.commit()
                updated += 1
                continue
            if len(today) + created >= PER_DAY:
                continue
            sources = claimcheck.build_sources(it, client, settings.github_token)
            out = claimcheck.check(xai, budget, it, sources)
            if embedder is None:
                from .embed import MiniLMEmbedder
                embedder = MiniLMEmbedder(cache_dir=os.environ.get("FASTEMBED_CACHE"))
            topic_id = link_topic(conn, embedder, it.embed_text(), settings.cluster_threshold)
            with conn.transaction(), conn.cursor() as cur:
                cur.execute("insert into breakouts (item_id, breakout_ratio, hourly_engagement, topic_id, verdict) "
                            "values (%s,%s,%s,%s,'unverified') returning id",
                            (it.id, ratio, json.dumps([eng]), topic_id))
                bid = cur.fetchone()[0]
                for s in sources:
                    cur.execute("insert into sources (breakout_id, kind, title, site, author, url, published_at, engagement) "
                                "values (%s,%s,%s,%s,%s,%s,%s,%s) returning id",
                                (bid, s.kind, s.title, s.site, s.author, s.url, s.published_at, s.engagement))
                    s.id = cur.fetchone()[0]
                out = claimcheck.finalize(out, sources)
                cur.execute("update breakouts set claim_summary=%s, verdict=%s, claim_rows=%s, context=%s where id=%s",
                            (out.claim_summary, out.verdict, json.dumps([r.model_dump() for r in out.claim_rows]),
                             claimcheck.context_json(out), bid))
            conn.commit()
            created += 1
        store.finish_job(run_id, True, len(items), None, budget.spent)
        print(json.dumps({"fetched": len(items), "created": created, "updated": updated, "cost_usd": round(budget.spent, 4)}))
        return 0
    except Exception as exc:
        store.finish_job(run_id, False, 0, repr(exc)[:2000], budget.spent)
        raise


if __name__ == "__main__":
    sys.exit(main())
