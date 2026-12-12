"""The Signal job: for the top trends, read what people are saying, keep only credible voices,
label each kept post's stance, and store the topic's mood plus a receipt of what was dropped.

    python -m jobs.run_signal

Sources: Hacker News comments (free, always) and X recent search (paid, only when
X_API_BEARER_TOKEN is set and the monthly budget allows). Plan: docs/signal-plan.md.
"""
from __future__ import annotations

import json
import logging
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone

import httpx

from . import labs, sentiment, voices
from .budget import Budget, month_start, monthly_budget, open_ledger
from .config import Settings
from .fetchers import hn_voices, x_search
from .fetchers.base import USER_AGENT
from .llm import pick_llm
from .store import PostgresStore
from .voices import Author, Post

log = logging.getLogger("run_signal")
TOP_N = int(os.environ.get("SIGNAL_TOPICS", "6"))
X_PER_TOPIC = int(os.environ.get("SIGNAL_X_POSTS", "25"))
HN_THREADS = 2
_STOP = {"the", "and", "for", "with", "new", "launch", "launches", "released", "release", "model", "models",
         "open", "source", "update", "announces", "from", "into", "that", "this", "your"}
# Platforms and big labs: CamelCase, but far too broad to search X for on their own.
_BROAD = {"openai", "chatgpt", "github", "youtube", "iphone", "ipad", "xai", "arxiv", "huggingface",
          "deepmind", "linkedin", "tiktok", "macos", "ios", "javascript", "typescript", "postgresql"}


def topic_terms(name: str) -> list[str]:
    """Search terms for a topic: its name plus words that name the thing on their own, i.e. model
    names with letters and digits (GPT-6.3) or CamelCase products (DeepSeek, OpenFace). Plain
    capitalised words ("Universal", "Brain") and bare versions ("2.0", "V4") match unrelated posts,
    and every unrelated author still costs a paid profile read, so they are left out.
    "GPT-6.3 Astra launch" -> ["GPT-6.3 Astra launch", "GPT-6.3"]."""
    name = re.sub(r'\s+', " ", re.sub(r'["()“”]', "", name)).strip()   # same string build_query searches
    words = [re.sub(r"['’]s$", "", w.strip(".,:;!?'‘’")) for w in name.split()]
    keep = [w for w in words if w.lower() not in _STOP and w.lower() not in _BROAD and
            ((len(w) >= 4 and re.search(r"\d", w) and re.search(r"[A-Za-z]", w)) or re.search(r"[a-z][A-Z]", w))]
    return [name] + [w for w in dict.fromkeys(keep) if w.lower() != name.lower()]


def pick_topics(conn, n: int) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute("select id, name, one_liner from topics where source_count >= 2 and not hidden "
                    "order by heat_score desc limit %s", (n,))
        return [dict(zip(("id", "name", "one_liner"), r)) for r in cur.fetchall()]


def hn_story_ids(conn, topic_id: int) -> list[str]:
    with conn.cursor() as cur:
        cur.execute("select i.external_id from items i join topic_items ti on ti.item_id = i.id "
                    "where ti.topic_id = %s and i.source = 'hn' and coalesce(i.comments, 0) > 5 "
                    "order by coalesce(i.score, 0) desc limit %s", (topic_id, HN_THREADS))
        return [r[0] for r in cur.fetchall()]


AUTHOR_COLS = ("handle", "name", "bio", "followers", "following", "listed", "karma", "created_at", "verified_type")


def cached_authors(conn, source: str, ids: list[str], now: datetime) -> dict[str, Author]:
    if not ids:
        return {}
    with conn.cursor() as cur:
        cur.execute(f"select author_id, {', '.join(AUTHOR_COLS)} from voice_authors "
                    "where source = %s and author_id = any(%s) and fetched_at >= %s",
                    (source, ids, now - x_search.AUTHOR_TTL))
        return {r[0]: Author(source=source, **dict(zip(AUTHOR_COLS, r[1:]))) for r in cur.fetchall()}


def save_authors(conn, source: str, authors: dict[str, Author], now: datetime) -> None:
    with conn.cursor() as cur:
        for aid, a in authors.items():
            vals = [getattr(a, c) for c in AUTHOR_COLS]
            cur.execute(f"insert into voice_authors (source, author_id, {', '.join(AUTHOR_COLS)}, fetched_at) "
                        f"values (%s, %s, {', '.join(['%s'] * len(AUTHOR_COLS))}, %s) "
                        "on conflict (source, author_id) do update set "
                        + ", ".join(f"{c} = excluded.{c}" for c in AUTHOR_COLS) + ", fetched_at = excluded.fetched_at",
                        (source, aid, *vals, now))


def x_posts(conn, xs: x_search.XSearch, budget: Budget, terms: list[str], now: datetime) -> list[Post]:
    query = x_search.build_query(terms[0], terms[1:])
    if not query:
        return []
    raw = xs.search(query, now - timedelta(days=2), X_PER_TOPIC)
    ids = sorted({r["author_id"] for r in raw if r["author_id"]})
    authors = cached_authors(conn, "x", ids, now)
    missing = [i for i in ids if i not in authors]
    if missing and budget.can_spend(xs.spent_unrecorded + len(missing) * x_search.PRICE_USER):
        fresh = xs.users(missing)
        save_authors(conn, "x", fresh, now)
        conn.commit()               # paid profiles stay cached whatever happens to the rest of the topic
        authors.update(fresh)
    return x_search.to_posts(raw, authors)


def hn_posts(conn, client: httpx.Client, story_ids: list[str], now: datetime) -> list[Post]:
    raw: list[dict] = []
    for sid in story_ids:
        try:
            raw += hn_voices.comments(client, sid)
        except httpx.HTTPError as exc:
            log.info("HN comments failed for %s: %s", sid, exc)
    handles = sorted({r["author"] for r in raw})
    authors = cached_authors(conn, "hn", handles, now)
    fresh = {}
    for h in handles:
        if h in authors:
            continue
        try:
            if (a := hn_voices.user(client, h)):
                fresh[h] = a
        except httpx.HTTPError:
            continue
    save_authors(conn, "hn", fresh, now)
    authors.update(fresh)
    return hn_voices.to_posts(raw, authors)


def _clean(s: str | None) -> str | None:
    return s.replace("\x00", "") if s else s


def save_topic(conn, topic_id: int, day: date, kept, labels, receipt: dict, seen: dict[str, int]) -> dict:
    rows = []
    with conn.cursor() as cur:
        for (p, v), (stance, quote) in zip(kept, labels):
            cur.execute(
                "insert into signal_posts (topic_id, source, external_id, url, text, author_handle, author_name, role, "
                "tier, credibility, sourced, reasons, stance, stance_quote, likes, reposts, replies, posted_at) "
                "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                "on conflict (topic_id, source, external_id) do update set text = excluded.text, "
                "credibility = excluded.credibility, reasons = excluded.reasons, "
                "stance = coalesce(excluded.stance, signal_posts.stance), "
                "stance_quote = coalesce(excluded.stance_quote, signal_posts.stance_quote), "
                "likes = excluded.likes, reposts = excluded.reposts, replies = excluded.replies, captured_at = now()",
                (topic_id, p.source, p.external_id, p.url, _clean(p.text)[:2000], p.author.handle, _clean(p.author.name), v.role,
                 v.tier, v.credibility, v.sourced, v.reasons, stance, quote, p.likes, p.reposts, p.replies, p.posted_at))
            rows.append((v.credibility, stance))
        m = sentiment.mood(rows)
        cur.execute(
            "insert into topic_mood (topic_id, day, positive, mixed, skeptical, neutral, kept, seen, receipt, sources) "
            "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) on conflict (topic_id, day) do update set "
            "positive = excluded.positive, mixed = excluded.mixed, skeptical = excluded.skeptical, "
            "neutral = excluded.neutral, kept = excluded.kept, seen = excluded.seen, receipt = excluded.receipt, "
            "sources = excluded.sources",
            (topic_id, day, m["positive"], m["mixed"], m["skeptical"], m["neutral"], len(kept), sum(seen.values()),
             json.dumps(receipt), json.dumps(seen)))
    return m


def record_cost(conn, run_id: int | None, budget: Budget) -> None:
    """Write spend so far onto this run's job_runs row, so a killed run still counts toward the budget."""
    if run_id is None:
        return
    with conn.cursor() as cur:
        cur.execute("update job_runs set cost_usd = %s where id = %s", (round(budget.spent, 4), run_id))
    conn.commit()


def run(conn, llm, budget: Budget, bearer: str, now: datetime, run_id: int | None = None) -> dict:
    client = httpx.Client(timeout=30, headers={"User-Agent": USER_AGENT})
    xs = x_search.XSearch(bearer) if bearer else None
    topics = pick_topics(conn, TOP_N)
    # Worst case per topic: the API returns at least 10 posts, and every author may be new.
    per_topic = x_search.estimate(1, max(10, min(100, X_PER_TOPIC)), new_author_share=1.0)
    x_state = "no key" if not xs else "on"
    llm_ok = True
    totals = {"seen": 0, "kept": 0, "receipt": {c: 0 for c in voices.REJECT_CODES}, "sources": {}, "labs": 0}
    if xs:          # official company posts first, so the per-run cap never squeezes them out
        try:
            totals["labs"] = labs.run(conn, xs, budget, now, cached_authors, save_authors)
        except Exception:
            conn.rollback()
            log.exception("labs: X search failed")
        finally:
            budget.record("x_labs", xs.take_unrecorded())
            record_cost(conn, run_id, budget)
    for t in topics:
        terms = topic_terms(t["name"])
        posts: list[Post] = []
        seen: dict[str, int] = {}
        try:
            hn = hn_posts(conn, client, hn_story_ids(conn, t["id"]), now)
            conn.commit()
            posts += hn
            seen["hn"] = len(hn)
        except Exception:
            conn.rollback()
            log.exception("HN voices failed for %s", t["name"])
        if x_state == "on" and not budget.can_spend(per_topic):
            x_state = "over budget"
        if x_state == "on":
            try:
                x = x_posts(conn, xs, budget, terms, now)
                posts += x
                seen["x"] = len(x)
            except Exception:
                conn.rollback()
                log.exception("X search failed for %s; no more X calls this run", t["name"])
                x_state = "error"
            finally:
                budget.record(f"x_signal:{t['id']}", xs.take_unrecorded())
                record_cost(conn, run_id, budget)
        if not posts:
            continue
        # HN comments sit under the topic's own threads, so only X posts need the topic-mention check.
        kept_hn, rec_hn = voices.screen([p for p in posts if p.source != "x"], now)
        kept_x, rec_x = voices.screen([p for p in posts if p.source == "x"], now, topic_terms=terms)
        kept = sorted(kept_hn + kept_x, key=lambda pv: -pv[1].credibility)[:40]
        receipt = {c: rec_hn[c] + rec_x[c] for c in voices.REJECT_CODES}
        labels = None
        if llm_ok:
            try:
                labels = sentiment.label(llm, t["name"], t.get("one_liner"), [p for p, _ in kept])
            except Exception:
                log.exception("stance labels crashed for %s", t["name"])
            if labels is None:
                llm_ok = False          # rate-limited or down: don't wait out retries on every topic
                log.warning("LLM unavailable; using the word-list stance for the rest of this run")
        if labels is None or (kept and all(st is None for st, _ in labels)):
            labels = sentiment.lexicon([p for p, _ in kept])     # never overwrite a mood with zeros
        try:
            m = save_topic(conn, t["id"], now.date(), kept, labels, receipt, seen)
            conn.commit()
        except Exception:
            conn.rollback()
            log.exception("signal save failed for %s", t["name"])
            continue
        log.info("%s: kept %d of %d, mood %+d", t["name"], len(kept), sum(seen.values()), sentiment.score(m))
        totals["seen"] += sum(seen.values())
        totals["kept"] += len(kept)
        for c in voices.REJECT_CODES:
            totals["receipt"][c] += receipt[c]
        for s, n in seen.items():
            totals["sources"][s] = totals["sources"].get(s, 0) + n
    with conn.cursor() as cur:
        cur.execute("insert into signal_runs (ran_at, seen, kept, receipt, sources) values (%s,%s,%s,%s,%s)",
                    (now, totals["seen"], totals["kept"], json.dumps(totals["receipt"]), json.dumps(totals["sources"])))
    conn.commit()
    totals["x"] = x_state
    totals["stance"] = "llm" if llm_ok else "word list"
    return totals


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = Settings()
    if not settings.db_url:
        log.error("SUPABASE_DB_URL is not set")
        return 2
    store = PostgresStore(settings.db_url)
    now = datetime.now(timezone.utc)
    run_id = store.start_job("signal", now)
    budget = Budget(store.month_to_date_cost(month_start(now)), monthly_budget(),
                    run_cap=float(os.environ.get("SIGNAL_RUN_CAP_USD", "2.5")), ledger=open_ledger(run_id, now))
    try:
        result = run(store.conn, pick_llm(), budget, os.environ.get("X_API_BEARER_TOKEN", ""), now, run_id)
    except Exception as exc:
        store.finish_job(run_id, False, 0, repr(exc)[:2000], budget.spent)
        raise
    store.finish_job(run_id, True, result["seen"], None, budget.spent)
    print(json.dumps({**result, "cost_usd": round(budget.spent, 4)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
