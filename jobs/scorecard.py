"""Weekly hype scorecard (spec section 5): revisit topics and breakouts from ~30 days ago
with free sources only, and write verdict_reviews.

Signals per topic:
  recent_items  items the 3-hourly ingest attached to the topic in the last 7 days
  hn_hits       HN stories in the last 7 days whose title mentions the topic (Algolia, free)
  stars         GitHub stars now vs. when we stored the repo (GitHub API, free)
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import httpx

log = logging.getLogger(__name__)
ALGOLIA = "https://hn.algolia.com/api/v1/search"
WINDOW = (27, 37)        # days ago: topics first seen in this window get reviewed


@dataclass
class Signals:
    recent_items: int = 0
    hn_hits: int = 0
    hn_url: str | None = None
    stars_then: int | None = None
    stars_now: int | None = None
    repo_url: str | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def star_growth(self) -> float | None:
        if self.stars_then and self.stars_now is not None:
            return self.stars_now / self.stars_then
        return None


def topic_outcome(s: Signals) -> str:
    """stuck | faded | too_early."""
    g = s.star_growth
    grew = g is not None and g >= 1.5 and (s.stars_now or 0) - (s.stars_then or 0) >= 200
    if s.recent_items >= 2 or s.hn_hits >= 2 or grew:
        return "stuck"
    if s.recent_items == 0 and s.hn_hits == 0 and (g is None or g < 1.15):
        return "faded"
    return "too_early"


def breakout_outcome(verdict: str | None, topic_outcome_now: str | None) -> str:
    """held = our claim verdict held up; overstated = it didn't; too_early = can't tell yet.
    A claim that checked out should be backed by a topic that stuck; a claim we called
    overstated or false should not have one that took off."""
    if verdict in (None, "unverified") or topic_outcome_now in (None, "too_early"):
        if verdict in ("overstated", "false") and topic_outcome_now is None:
            return "held"          # no lasting topic formed around a claim we doubted
        return "too_early"
    if verdict == "checks_out":
        return "held" if topic_outcome_now == "stuck" else "overstated"
    return "held" if topic_outcome_now == "faded" else "overstated"


def evidence(s: Signals) -> tuple[str, str | None]:
    parts = []
    if s.recent_items:
        parts.append(f"{s.recent_items} new item{'s' * (s.recent_items != 1)} from our sources this week")
    if s.hn_hits:
        parts.append(f"{s.hn_hits} HN thread{'s' * (s.hn_hits != 1)} this week")
    if s.stars_then and s.stars_now is not None:
        parts.append(f"GitHub stars {s.stars_then:,} → {s.stars_now:,}")
    if not parts:
        parts.append("no new discussion this week")
    return "; ".join(parts), s.repo_url or s.hn_url


def hn_mentions(client: httpx.Client, name: str, since: datetime) -> tuple[int, str | None]:
    q = re.sub(r"[^\w .+-]", " ", name).strip()
    if len(q) < 3:
        return 0, None
    r = client.get(ALGOLIA, params={"query": f'"{q}"', "tags": "story",
                                    "numericFilters": f"created_at_i>{int(since.timestamp())},points>=5"})
    r.raise_for_status()
    hits = [h for h in r.json().get("hits", []) if q.lower() in (h.get("title") or "").lower()]
    url = f"https://hn.algolia.com/?q={httpx.QueryParams({'q': q})['q']}&dateRange=pastWeek" if hits else None
    return len(hits), url


def github_stars(client: httpx.Client, repo_url: str, token: str = "") -> int | None:
    m = re.match(r"https://github\.com/([^/]+/[^/#?]+)", repo_url)
    if not m:
        return None
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    r = client.get(f"https://api.github.com/repos/{m.group(1)}", headers=headers)
    return r.json().get("stargazers_count") if r.status_code == 200 else None


def measure(conn, client: httpx.Client, topic_id: int, name: str, now: datetime, token: str = "") -> Signals:
    s = Signals()
    week = now - timedelta(days=7)
    with conn.cursor() as cur:
        cur.execute("select count(*) from topic_items ti join items i on i.id = ti.item_id "
                    "where ti.topic_id = %s and coalesce(i.posted_at, i.fetched_at) >= %s "
                    "and i.source not in ('x', 'bsky')", (topic_id, week))   # free sources only (spec)
        s.recent_items = cur.fetchone()[0]
        cur.execute("select i.url, i.stars from topic_items ti join items i on i.id = ti.item_id "
                    "where ti.topic_id = %s and i.source = 'github' order by i.stars desc nulls last limit 1",
                    (topic_id,))
        row = cur.fetchone()
    if row:
        s.repo_url, s.stars_then = row[0], row[1]
        try:
            s.stars_now = github_stars(client, row[0], token)
        except httpx.HTTPError as exc:
            s.notes.append(f"github: {exc}")
    try:
        s.hn_hits, s.hn_url = hn_mentions(client, name, week)
    except httpx.HTTPError as exc:
        s.notes.append(f"hn: {exc}")
    return s


def run(conn, client: httpx.Client, now: datetime, token: str = "") -> dict:
    lo, hi = now - timedelta(days=WINDOW[1]), now - timedelta(days=WINDOW[0])
    reviewed: dict[int, str] = {}
    counts = {"topics": 0, "breakouts": 0}
    with conn.cursor() as cur:
        cur.execute(
            """select t.id, t.name, coalesce(v.verdict, e.legit_verdict) from topics t
               left join verdict_log v on v.topic_id = t.id
               left join explainers e on e.topic_id = t.id
               where t.source_count >= 2 and not t.hidden and t.first_seen between %s and %s
                 and not exists (select 1 from verdict_reviews r where r.topic_id = t.id and r.breakout_id is null)""",
            (lo, hi))
        topics = cur.fetchall()
    for tid, name, verdict in topics:
        s = measure(conn, client, tid, name, now, token)
        outcome = topic_outcome(s)
        text, url = evidence(s)
        with conn.cursor() as cur:
            cur.execute("insert into verdict_reviews (topic_id, verdict_then, outcome_now, evidence, evidence_url) "
                        "values (%s,%s,%s,%s,%s)", (tid, verdict, outcome, text, url))
        conn.commit()
        reviewed[tid] = outcome
        counts["topics"] += 1

    with conn.cursor() as cur:
        cur.execute(
            """select b.id, b.verdict, b.topic_id, t.name, i.url from breakouts b
               join items i on i.id = b.item_id left join topics t on t.id = b.topic_id
               where b.detected_at between %s and %s
                 and not exists (select 1 from verdict_reviews r where r.breakout_id = b.id)""", (lo, hi))
        breakouts = cur.fetchall()
    for bid, verdict, tid, tname, post_url in breakouts:
        t_out, text, url = None, "no topic formed around this post", post_url
        if tid:
            s = measure(conn, client, tid, tname, now, token)
            t_out = reviewed.get(tid) or topic_outcome(s)
            text, url = evidence(s)
            text = f"Linked trend {t_out.replace('_', ' ')}: {text}"
            url = url or post_url
        with conn.cursor() as cur:
            cur.execute("insert into verdict_reviews (breakout_id, verdict_then, outcome_now, evidence, evidence_url) "
                        "values (%s,%s,%s,%s,%s)", (bid, verdict, breakout_outcome(verdict, t_out), text, url))
        conn.commit()
        counts["breakouts"] += 1
    return counts
