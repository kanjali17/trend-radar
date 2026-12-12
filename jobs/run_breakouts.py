"""Breakout posts job: free sources (Hacker News, Bluesky) → breakout ratio → claim check → DB.

    python -m jobs.run_breakouts
Free: Hacker News needs nothing. Bluesky needs BLUESKY_HANDLE + BLUESKY_APP_PASSWORD (free).
Claim checks use the free Gemini key (GEMINI_API_KEY). The paid X API search runs only if
X_API_BEARER_TOKEN is set, once a day at X_BREAKOUT_HOURS (UTC, default 14); X_BREAKOUTS=1 forces it every run.
"""
from __future__ import annotations

import json
import logging
import os
import statistics
import sys
from datetime import datetime, timedelta, timezone

from . import claimcheck, score
from .budget import Budget, month_start, monthly_budget, open_ledger
from .config import Settings
from .creators import CREATOR_BY_HANDLE
from .fetchers import bluesky
from .fetchers.hn_breakouts import fetch_hn_breakouts
from .fetchers.x_breakouts import MAX_RESULTS, PRICE_POST, PRICE_USER, fetch_x
from .llm import pick_llm
from .models import Item
from .store import ITEM_FIELDS, PostgresStore

log = logging.getLogger("run_breakouts")
# Minimum engagement (likes + reposts + replies, or HN points + comments) to qualify.
MIN_ENGAGEMENT = {"x": int(os.environ.get("BREAKOUT_MIN_LIKES", "1000")), "bsky": 300, "hn": 150}
PER_DAY = 10
POST_SOURCES = ("x", "bsky")
MIN_RATIO = float(os.environ.get("BREAKOUT_MIN_RATIO", "3"))   # "far more than usual"
HN_FLOOR = 30.0   # a typical front-page story gets ~30 points + comments in its first hours


def x_due(now: datetime, last_fetch: datetime | None) -> bool:
    """Whether this run should buy the X search. Daily mode: the first run at or after a listed UTC hour
    that hasn't fetched since that hour, so a duplicate dispatch doesn't pay twice and a late one still runs."""
    mode = os.environ.get("X_BREAKOUTS", "daily")
    if mode in ("1", "always"):
        return True
    if mode in ("0", "off"):
        return False
    hours = sorted({int(h) for h in os.environ.get("X_BREAKOUT_HOURS", "14").split(",") if h.strip().isdigit()})
    passed = [h for h in hours if h <= now.hour]
    if not passed:
        return False
    due_at = now.replace(hour=passed[-1], minute=0, second=0, microsecond=0)
    return last_fetch is None or last_fetch < due_at


def last_x_fetch(conn) -> datetime | None:
    """When the breakout search last ran. Creator-feed posts (jobs/creators.py) are X items too, but
    they come from another search and must not make the breakout search look done for the day."""
    with conn.cursor() as cur:
        cur.execute("select max(fetched_at) from items where source = 'x' and not (lower(author) = any(%s))",
                    (list(CREATOR_BY_HANDLE),))
        return cur.fetchone()[0]


def load_items(conn, since: datetime, keys: list[tuple[str, str]]) -> list[Item]:
    """Stored X/Bluesky posts from the last 30 days (for author medians) plus this run's candidates."""
    with conn.cursor() as cur:
        cur.execute(f"select id, {', '.join(ITEM_FIELDS)} from items where (source = any(%s) and posted_at >= %s) "
                    "or (source, external_id) in (select * from unnest(%s::text[], %s::text[]))",
                    (list(POST_SOURCES), since, [k[0] for k in keys], [k[1] for k in keys]))
        out = []
        for r in cur.fetchall():
            it = Item(**dict(zip(ITEM_FIELDS, r[1:])))
            it.id = r[0]
            out.append(it)
    return out


def author_medians(items: list[Item]) -> dict[int, float]:
    """Median engagement of each author's *other* stored posts (free: no extra API reads)."""
    by_author: dict[tuple[str, str], list[Item]] = {}
    for it in items:
        if it.source in POST_SOURCES:
            by_author.setdefault((it.source, it.author or ""), []).append(it)
    out = {}
    for posts in by_author.values():
        for it in posts:
            others = [score.engagement_total(p) for p in posts if p.id != it.id]
            if len(others) >= 3:
                out[it.id] = statistics.median(others)
    return out


def link_topic(conn, embedder, text: str, threshold: float) -> int | None:
    vec = embedder.embed([text])[0]
    with conn.cursor() as cur:
        cur.execute("select id, 1 - (centroid <=> %s) as sim from topics where source_count >= 2 and centroid is not null "
                    "order by centroid <=> %s limit 1", (vec, vec))
        row = cur.fetchone()
    return row[0] if row and row[1] >= threshold else None


def save_check(cur, bid: int, sources, out) -> None:
    for s in sources:
        cur.execute("insert into sources (breakout_id, kind, title, site, author, url, published_at, engagement) "
                    "values (%s,%s,%s,%s,%s,%s,%s,%s) returning id",
                    (bid, s.kind, s.title, s.site, s.author, s.url, s.published_at, s.engagement))
        s.id = cur.fetchone()[0]
    out = claimcheck.finalize(out, sources)
    # A summary marks the post as checked, so the hourly backfill doesn't retry it forever.
    # The fallback is the post's own title, so it cites the post (source 1).
    if not out.claim_summary and sources[0].title:
        out.claim_summary, out.claim_summary_source_ids = sources[0].title[:200], [sources[0].id]
    cur.execute("update breakouts set claim_summary=%s, claim_summary_source_ids=%s, verdict=%s, claim_rows=%s, "
                "context=%s where id=%s",
                (out.claim_summary, out.claim_summary_source_ids, out.verdict,
                 json.dumps([r.model_dump() for r in out.claim_rows]), claimcheck.context_json(out), bid))


def recheck(conn, xai, budget, client, settings, it: Item, bid: int) -> None:
    sources = claimcheck.build_sources(it, client, settings.github_token)
    out = claimcheck.check(xai, budget, it, sources)
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("delete from sources where breakout_id = %s", (bid,))
        save_check(cur, bid, sources, out)
    conn.commit()


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = Settings()
    bearer = os.environ.get("X_API_BEARER_TOKEN", "")
    if not settings.db_url:
        log.error("SUPABASE_DB_URL is not set")
        return 2
    store = PostgresStore(settings.db_url)
    conn = store.conn
    now = datetime.now(timezone.utc)
    run_id = store.start_job("breakouts", now)
    budget = Budget(store.month_to_date_cost(month_start(now)), monthly_budget(),
                    run_cap=float(os.environ.get("BREAKOUT_RUN_CAP_USD", "1.0")), ledger=open_ledger(run_id, now))
    xai = pick_llm()
    created = updated = checked = 0
    client = claimcheck.http_client()
    try:
        items: list[Item] = []
        hn_medians: dict[str, float] = {}
        fetched: dict[str, int | str] = {}
        try:
            hn_items, hn_medians = fetch_hn_breakouts(client, now)
            items += hn_items
            fetched["hn"] = len(hn_items)
        except Exception as exc:  # one source failing must not stop the others
            log.warning("HN breakouts failed: %s", exc)
            fetched["hn"] = f"error: {exc}"[:120]
        if (bs := bluesky.creds()):
            try:
                bs_items = bluesky.fetch_bluesky(client, now, *bs)
                items += bs_items
                fetched["bsky"] = len(bs_items)
            except Exception as exc:
                log.warning("Bluesky failed: %s", exc)
                fetched["bsky"] = f"error: {exc}"[:120]
        # Hourly X search would cost about $9 a day, so it runs once a day (UTC hours in X_BREAKOUT_HOURS,
        # default the US morning) to catch posts breaking out; X_BREAKOUTS=1 forces every run, =0 turns it off.
        if bearer and x_due(now, last_x_fetch(conn)) and budget.can_spend(MAX_RESULTS * (PRICE_POST + PRICE_USER)):
            try:
                x_items, cost = fetch_x(bearer, now)
                budget.record("x_api_search", cost)
                items += x_items
                fetched["x"] = len(x_items)
            except Exception as exc:        # cap reached or a rejected query: keep the HN and Bluesky breakouts
                log.warning("X breakouts failed: %s", exc)
                fetched["x"] = f"error: {exc}"[:120]
        store.upsert_items(items, now)

        recent = load_items(conn, now - timedelta(days=30), [(it.source, it.external_id) for it in items])
        medians = author_medians(recent)
        fresh = {(it.source, it.external_id) for it in items}
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        with conn.cursor() as cur:
            cur.execute("select b.item_id, b.id, b.hourly_engagement, b.claim_summary is null, b.detected_at >= %s "
                        "from breakouts b join items i on i.id = b.item_id "
                        "where b.detected_at >= %s or (i.source, i.external_id) in (select * from unnest(%s::text[], %s::text[]))",
                        (day_start, day_start, [k[0] for k in fresh], [k[1] for k in fresh]))
            rows = cur.fetchall()
            existing = {r[0]: (r[1], r[2] or []) for r in rows}
            today = {r[0] for r in rows if r[4]}
            recheck_all = os.environ.get("BREAKOUT_RECHECK") == "1"     # manual: redo today's claim checks
            unchecked = {r[0] for r in rows if r[3] or (recheck_all and r[4])}
        conn.commit()

        candidates = []
        for it in recent:
            if (it.source, it.external_id) not in fresh or not it.posted_at or it.posted_at < now - timedelta(hours=24):
                continue
            if score.engagement_total(it) < MIN_ENGAGEMENT.get(it.source, 10**9):
                continue
            if it.source == "hn":       # karma isn't an audience size; compare with the author's usual stories
                ratio = score.breakout_ratio(score.engagement_first_6h(it, now), None,
                                             hn_medians.get(it.external_id), floor=HN_FLOOR)
            else:
                ratio = score.breakout_ratio(score.engagement_first_6h(it, now), it.author_followers,
                                             medians.get(it.id))
            if ratio >= MIN_RATIO:
                candidates.append((ratio, it))
        candidates.sort(key=lambda c: -c[0])

        embedder = None
        for ratio, it in candidates:
            eng = score.engagement_total(it)
            if it.id in existing:
                bid, hourly = existing[it.id]
                with conn.transaction(), conn.cursor() as cur:
                    cur.execute("update breakouts set breakout_ratio = %s, hourly_engagement = %s where id = %s",
                                (ratio, json.dumps((hourly + [eng])[-24:]), bid))
                conn.commit()
                updated += 1
                if it.id in unchecked and xai.enabled:    # saved before an LLM key existed: check it now
                    try:
                        recheck(conn, xai, budget, client, settings, it, bid)
                        checked += 1
                    except Exception:
                        conn.rollback()
                        log.exception("claim check backfill failed for %s", it.url)
                continue
            if len(today) + created >= PER_DAY:
                continue
            try:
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
                    save_check(cur, bid, sources, out)
                conn.commit()
                created += 1
            except Exception:  # one post failing must not stop the run
                conn.rollback()
                log.exception("breakout failed for %s", it.url)
        store.finish_job(run_id, True, len(items), None, budget.spent)
        print(json.dumps({"fetched": fetched, "created": created, "updated": updated, "backfilled": checked, "cost_usd": round(budget.spent, 4)}))
        return 0
    except Exception as exc:
        store.finish_job(run_id, False, 0, repr(exc)[:2000], budget.spent)
        raise


if __name__ == "__main__":
    sys.exit(main())
