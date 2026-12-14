"""Explainers (spec section 5): sources, X takes, primary-source text, one generation call.

Runs for the top ~10 visible topics, only when a topic has no explainer yet or its heat jumped
more than 15 points since the last one, and never more often than every 12 hours per topic.
"""
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from .budget import Budget
from . import actors
from .creators import CREATOR_BY_HANDLE, CREATORS
from .fetchers.base import USER_AGENT
from .models import Item
from .schemas import INTEREST_TAGS, clean_explainer, parse_explainer, remap_ids
from .score import raw_engagement
from .xai import XAI, parse_json, render
from .fetchers.base import strip_html

log = logging.getLogger(__name__)
PROMPTS = Path(__file__).parent / "prompts"
TOP_N = int(os.environ.get("EXPLAIN_TOP_N", "50"))      # every story in the Radar's top 50 gets an explainer
PER_RUN = int(os.environ.get("EXPLAIN_PER_RUN", "10"))  # paced: hourly runs fill the top 50 in about 5 hours
PAID_TAKES_TOP = 10   # with xAI (paid tokens and X Search) explainers stay limited to the top 10, as before
HEAT_JUMP = 15
CACHE_HOURS = 12
MAX_X_POSTS = 12
_STATUS = re.compile(r"^https?://(?:x|twitter)\.com/([A-Za-z0-9_]{1,15})/status/(\d+)")

SITE = {"github": "GitHub", "hf_model": "Hugging Face", "hf_paper": "Hugging Face Papers", "arxiv": "arXiv",
        "hn": "Hacker News", "reddit": "Reddit", "rss": "Blog", "x": "X"}


@dataclass
class SourceRow:
    kind: str                     # origin | primary | discussion | x_post
    title: str | None
    site: str
    author: str | None
    url: str
    published_at: datetime | None
    engagement: str | None
    text: str = ""                # what the LLM sees; not stored
    id: int | None = None
    evidence: bool = False        # from a paper/repo/docs/model card, so it can back a verdict


def engagement_label(it: Item) -> str | None:
    k = it.kind
    if k == "github":
        return f"{it.stars:,} stars" if it.stars else None
    if k == "hf_model":
        return f"{it.likes:,} likes" if it.likes else None
    if k == "hf_paper":
        return f"{it.likes:,} upvotes" if it.likes else None
    if k == "hn":
        return f"{it.score or 0:,} points · {it.comments or 0:,} comments"
    if k == "reddit":
        return f"{it.score or 0:,} upvotes · {it.comments or 0:,} comments"
    if k == "x":
        return f"{it.likes or 0:,} likes · {it.reposts or 0:,} reposts"
    return None


PRIMARY_KINDS = ("github", "hf_model", "hf_paper", "arxiv", "rss")
POST_KINDS = ("post", "x_post")       # community posts/comments that takes may cite
HN_ITEM = "https://hacker-news.firebaseio.com/v0/item/{}.json"
MAX_COMMENTS = 10


# Repo or model names that mark a port, quantization or wrapper of someone else's model.
# The marker follows the model's name ("Qwen3-8B-GGUF", "whisper-mlx-4bit", "transcribe-metal"). A name that
# starts with it ("mlx-lm", "onnx-tensorrt") is a tool or the framework itself, not a port. Plain POSIX
# syntax, because pick_topics runs the same pattern in Postgres.
DERIVATIVE_NAME = (r"[-_.](gguf|ggufs|mlx|metal|onnx|coreml|awq|gptq|exl2|int[2-8]|[2-8]-?bits?|bnb|quantized)"
                   r"([-_.][^/]*)?$")


def is_derivative(it: Item) -> bool:
    """A third-party port or quantization of a model (an MLX or GGUF build, a Metal port). It is a useful
    "Try it" link, but it says nothing about whether the original's claims hold, so it is not evidence.
    Repos and models from a known lab's own org are never derivatives."""
    if it.kind not in ("github", "hf_model"):
        return False
    m = re.match(r"https?://(?:www\.)?(?:github\.com|huggingface\.co)/([^/?#]+)/([^/?#]+)", it.url or "")
    if not m or actors.owner_of_url(it.url):
        return False
    return bool(re.search(DERIVATIVE_NAME, m.group(2), re.I))


def build_sources(items: list[Item]) -> list[SourceRow]:
    """Sort a topic's items into origin / primary / discussion sources (spec step 1)."""
    def row(it: Item, kind: str) -> SourceRow:
        site = it.author if it.kind == "news" else SITE.get(it.kind, it.source)
        return SourceRow(kind, it.title, site, it.author, it.url, it.posted_at,
                         engagement_label(it), text=f"{it.title or ''}\n{(it.body or '')[:1500]}",
                         evidence=it.kind in PRIMARY_KINDS and not is_derivative(it))

    primaries = [it for it in items if it.kind in PRIMARY_KINDS]
    discussions = sorted((it for it in items if it.kind in ("hn", "reddit")),
                         key=lambda it: -(raw_engagement(it) or 0))[:4]
    # Press coverage is discussion, never evidence for a verdict.
    discussions += sorted((it for it in items if it.kind == "news"),
                          key=lambda it: it.posted_at or datetime.max.replace(tzinfo=timezone.utc))[:2]
    dated = [it for it in primaries + discussions if it.posted_at]
    origin = min(dated, key=lambda it: it.posted_at) if dated else None
    rows: list[SourceRow] = []
    if origin:
        rows.append(row(origin, "origin"))
    rank = {"github": 0, "hf_model": 1, "arxiv": 2, "hf_paper": 3, "rss": 4}
    for it in sorted(primaries, key=lambda it: rank.get(it.kind, 9))[:4]:
        if it is not origin:
            rows.append(row(it, "primary"))
    for it in discussions:
        if it is not origin:
            rows.append(row(it, "discussion"))
    # Creator posts on X: never evidence and never the origin; the two most engaged.
    for it in sorted((it for it in items if it.kind == "x"),
                     key=lambda it: -((it.likes or 0) + (it.reposts or 0) + (it.comments or 0)))[:2]:
        r = row(it, "x_post")
        r.author = f"@{it.author}"
        role = CREATORS.get(CREATOR_BY_HANDLE.get((it.author or "").lower(), ""), "X user")
        r.text = f"@{it.author} ({role}): {it.body or it.title or ''}"[:1500]
        rows.append(r)
    return rows


def fetch_primary_text(src: SourceRow, client: httpx.Client, github_token: str = "") -> str:
    """README / model card / abstract for a primary source; falls back to the item text."""
    url = src.url
    try:
        if m := re.match(r"https://github\.com/([^/]+/[^/#?]+)", url):
            headers = {"Accept": "application/vnd.github.raw+json"}
            if github_token:
                headers["Authorization"] = f"Bearer {github_token}"
            r = client.get(f"https://api.github.com/repos/{m.group(1)}/readme", headers=headers)
            if r.status_code == 200:
                return r.text[:5000]
        elif m := re.match(r"https://huggingface\.co/(?!papers/)([^/]+/[^/#?]+)", url):
            r = client.get(f"https://huggingface.co/{m.group(1)}/raw/main/README.md")
            if r.status_code == 200:
                return re.sub(r"^---.*?---", "", r.text, flags=re.S)[:5000]
    except httpx.HTTPError as exc:
        log.info("primary text fetch failed for %s: %s", url, exc)
    return src.text


def x_takes(xai: XAI, budget: Budget, name: str, one_liner: str | None, keywords: list[str],
            since: datetime) -> list[SourceRow]:
    """xAI X Search for opinionated posts. Only posts whose URL appears in the API's citations are kept."""
    if not budget.can_spend(0.25):
        return []
    prompt = render((PROMPTS / "x_takes.md").read_text(),
        name=name, one_liner=one_liner or "", keywords=", ".join(keywords) or name, max_posts=MAX_X_POSTS)
    tool = {"type": "x_search", "from_date": since.date().isoformat()}
    res = xai.respond(prompt, tools=[tool], max_turns=2, max_output_tokens=3000)
    budget.record(f"x_search:{name}", res.cost_usd)
    try:
        posts = parse_json(res.text)
    except ValueError:
        log.warning("x_takes: no JSON for %s", name)
        return []
    cited = {_canon(u) for u in res.citations if _STATUS.match(u)}
    rows = []
    for p in posts if isinstance(posts, list) else []:
        url = _canon(str(p.get("url", "")))
        if not url or url not in cited:
            continue
        handle = (p.get("handle") or _STATUS.match(url).group(1)).lstrip("@")
        likes = p.get("likes")
        rows.append(SourceRow("x_post", (p.get("text") or "")[:280], "X", f"@{handle}", url, None,
                              f"{likes:,} likes" if isinstance(likes, int) else None,
                              text=f"@{handle} ({p.get('role') or 'X user'}) [{p.get('side')}]: {p.get('text')}"))
    return rows[:MAX_X_POSTS]


def community_takes(client: httpx.Client, items: list[Item], per_thread: int = 5) -> list[SourceRow]:
    """Free replacement for X Search: the top-ranked comments on the topic's best HN threads.
    HN's `kids` list is already in ranked order. Each comment becomes a `post` source."""
    threads = sorted((it for it in items if it.kind == "hn"), key=lambda it: -(raw_engagement(it) or 0))[:2]
    rows: list[SourceRow] = []
    for it in threads:
        try:
            kids = (client.get(HN_ITEM.format(it.external_id)).json() or {}).get("kids") or []
            for kid in kids[:per_thread * 2]:
                c = client.get(HN_ITEM.format(kid)).json() or {}
                text = strip_html(c.get("text") or "")
                if c.get("deleted") or c.get("dead") or len(text) < 80:
                    continue
                posted = datetime.fromtimestamp(c["time"], timezone.utc) if c.get("time") else None
                rows.append(SourceRow("post", text[:200], "Hacker News", c.get("by"),
                                      f"https://news.ycombinator.com/item?id={kid}", posted, None,
                                      text=f"{c.get('by')} (HN comment on \"{it.title}\"): {text[:1200]}"))
                if sum(1 for r in rows if it.title in r.text) >= per_thread:
                    break
        except (httpx.HTTPError, ValueError) as exc:
            log.info("HN comments failed for %s: %s", it.external_id, exc)
    return rows[:MAX_COMMENTS]


def _canon(url: str) -> str:
    m = _STATUS.match(url.strip())
    return f"https://x.com/{m.group(1)}/status/{m.group(2)}" if m else ""


def numbered(sources: list[SourceRow]) -> str:
    out = []
    for i, s in enumerate(sources, 1):
        meta = " · ".join(x for x in [s.site, s.kind, "EVIDENCE" if s.evidence else None,
                                      s.published_at.date().isoformat() if s.published_at else None, s.engagement] if x)
        out.append(f"[{i}] {s.title or s.url}\n({meta}) {s.url}\n{s.text.strip()[:2500]}")
    return "\n\n".join(out)


def generate(xai: XAI, budget: Budget, topic: dict, sources: list[SourceRow]):
    """One generation call returning strict JSON; retry once on invalid JSON. Ids are 1-based positions."""
    prompt = render((PROMPTS / "explain.md").read_text(),
        name=topic["name"], category=topic.get("category") or "", one_liner=topic.get("one_liner") or "",
        sources=numbered(sources), interests=", ".join(INTEREST_TAGS))
    evidence = [i for i, s in enumerate(sources, 1) if s.evidence]
    note, best = "", None
    for attempt in (1, 2):
        if not budget.can_spend(0.02):
            return best
        res = xai.respond(prompt + note, max_output_tokens=3500)
        budget.record(f"explain:{topic['slug']}", res.cost_usd)
        try:
            best = parse_explainer(parse_json(res.text))
        except (ValueError, TypeError) as exc:
            log.warning("explainer JSON invalid for %s (attempt %d): %s", topic["slug"], attempt, exc)
            note = "\n\nYour last reply was not valid JSON. Reply with JSON only."
            continue
        if not evidence or cites_evidence(best, evidence, len(sources)):
            return best
        # The model had primary evidence but checked every claim against comments, which forces "too early".
        log.info("explainer for %s cites no evidence in legit_rows (attempt %d)", topic["slug"], attempt)
        note = (f"\n\nYour last reply's legit_rows cited no EVIDENCE source. Sources {evidence} are EVIDENCE. "
                "Check each claim against them and put at least one of those numbers in each row's source_ids. "
                "Reply with the full JSON object only.")
    return best


def cites_evidence(out, evidence: list[int], n: int) -> bool:
    """True when some legit row that will survive validation (every id one of the n 1-based positions)
    cites an evidence source. Runs before finalize, so ids are still positions."""
    return any(r.source_ids and all(1 <= i <= n for i in r.source_ids) and set(r.source_ids) & set(evidence)
               for r in out.legit_rows)


def finalize(out, sources: list[SourceRow]):
    """Map 1-based positions to stored source ids and drop unsourced elements."""
    pos_to_id = {i: s.id for i, s in enumerate(sources, 1)}
    for coll in (out.summary, out.eli5, out.legit_rows, out.glossary):
        for el in coll:
            el.source_ids = remap_ids(el.source_ids, pos_to_id)
    out.affects_source_ids = remap_ids(out.affects_source_ids, pos_to_id)
    out.action_source_ids = remap_ids(out.action_source_ids, pos_to_id)
    for t in out.takes:
        t.source_id = pos_to_id.get(t.source_id, -1)
    for e in out.timeline:
        e.source_id = pos_to_id.get(e.source_id, -1)
    valid = {s.id for s in sources}
    return clean_explainer(out, valid, {s.id for s in sources if s.kind in POST_KINDS},
                           {s.url for s in sources}, {s.id for s in sources if s.evidence},
                           [s.url for s in sources if s.evidence])


# ---------------------------------------------------------------- database

def pick_topics(conn, now: datetime) -> list[dict]:
    """Top-N visible topics that need an explainer: none yet, heat jumped since the last one, the
    last one predates cited affects/action/glossary (affects_source_ids is null only on those rows),
    or its verdict was "too early" at least CACHE_HOURS ago while a primary item exists to check it against."""
    sql = """
    with ranked as (
      select t.id, t.slug, t.name, t.one_liner, t.category, t.heat_score, e.generated_at, e.legit_verdict,
             row_number() over (order by t.importance desc nulls last, t.heat_score desc) as rank,
             (e.topic_id is not null and e.affects_source_ids is null) as uncited_fields,
             (select s.heat_score from snapshots s where s.topic_id = t.id and s.taken_at <= e.generated_at
              order by s.taken_at desc limit 1) as heat_then,
             exists (select 1 from topic_items ti join items i on i.id = ti.item_id
                     where ti.topic_id = t.id and i.source in ('github', 'hf', 'arxiv', 'rss')
                       and i.url !~* ('^https?://(www[.])?(github[.]com|huggingface[.]co)/[^/]+/[^/?#]*' || %s))
               as has_evidence
      from topics t left join explainers e on e.topic_id = t.id
      where t.visible and not t.hidden
      order by t.importance desc nulls last, t.heat_score desc limit %s)   -- the Radar's order
    select id, slug, name, one_liner, category, rank from ranked
    where generated_at is null
       or uncited_fields
       or (generated_at < %s and legit_verdict = 'too_early' and has_evidence)
       or (generated_at < %s and heat_score - coalesce(heat_then, 0) > %s)
    order by generated_at is not null, rank   -- missing explainers first, then the Radar's order
    """
    with conn.cursor() as cur:
        cur.execute(sql, (DERIVATIVE_NAME, TOP_N, now - timedelta(hours=CACHE_HOURS),
                          now - timedelta(hours=CACHE_HOURS), HEAT_JUMP))
        cols = [d.name for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


def topic_items(conn, topic_id: int) -> list[Item]:
    from .store import ITEM_FIELDS

    with conn.cursor() as cur:
        cur.execute(f"select i.id, {', '.join('i.' + f for f in ITEM_FIELDS)} from items i "
                    "join topic_items ti on ti.item_id = i.id where ti.topic_id = %s", (topic_id,))
        out = []
        for r in cur.fetchall():
            it = Item(**dict(zip(ITEM_FIELDS, r[1:])))
            it.id = r[0]
            out.append(it)
        return out


def save(conn, topic_id: int, sources: list[SourceRow], out, cost: float, related: list[int],
         model: str = "grok-4.3") -> None:
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("delete from sources where topic_id = %s", (topic_id,))
        for s in sources:
            cur.execute(
                "insert into sources (topic_id, kind, title, site, author, url, published_at, engagement) "
                "values (%s,%s,%s,%s,%s,%s,%s,%s) returning id",
                (topic_id, s.kind, s.title, s.site, s.author, s.url, s.published_at, s.engagement))
            s.id = cur.fetchone()[0]
        out = finalize(out, sources)
        if not out.summary:
            raise ValueError("no sourced summary sentences survived validation")
        j = lambda xs: json.dumps([x.model_dump() for x in xs])  # noqa: E731
        cur.execute(
            """insert into explainers (topic_id, summary, eli5, affects, affects_source_ids, action, action_label,
                 action_url, action_meta, action_reason, action_source_ids, legit_verdict, legit_confidence,
                 legit_rows, takes, timeline, glossary, related_topic_ids, model, cost_usd, generated_at)
               values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,now())
               on conflict (topic_id) do update set summary=excluded.summary, eli5=excluded.eli5,
                 affects=excluded.affects, affects_source_ids=excluded.affects_source_ids,
                 action=excluded.action, action_label=excluded.action_label,
                 action_url=excluded.action_url, action_meta=excluded.action_meta,
                 action_reason=excluded.action_reason, action_source_ids=excluded.action_source_ids,
                 legit_verdict=excluded.legit_verdict,
                 legit_confidence=excluded.legit_confidence, legit_rows=excluded.legit_rows,
                 takes=excluded.takes, timeline=excluded.timeline, glossary=excluded.glossary,
                 related_topic_ids=excluded.related_topic_ids, model=excluded.model,
                 cost_usd=excluded.cost_usd, generated_at=now()""",
            # The id arrays are always written ('{}' when empty), so pick_topics' backfill check is null
            # only for explainers saved before these columns existed.
            (topic_id, j(out.summary), j(out.eli5), out.affects, out.affects_source_ids, out.action,
             out.action_label, out.action_url, out.action_meta, out.action_reason, out.action_source_ids,
             out.legit_verdict, out.legit_confidence, j(out.legit_rows),
             j(out.takes), j(out.timeline), j(out.glossary), related, model, round(cost, 4)))
        cur.execute("update topics set interest_tags = %s where id = %s", (out.interest_tags, topic_id))
        # The scorecard judges the first real verdict; too_early is a placeholder until one arrives.
        cur.execute("insert into verdict_log (topic_id, verdict, confidence) values (%s,%s,%s) "
                    "on conflict (topic_id) do update set verdict = excluded.verdict, confidence = excluded.confidence "
                    "where verdict_log.verdict = 'too_early' and excluded.verdict <> 'too_early'", (topic_id, out.legit_verdict, out.legit_confidence))


def related_topics(conn, topic_id: int, k: int = 4) -> list[int]:
    with conn.cursor() as cur:
        cur.execute(
            "select o.id from topics t, topics o where t.id = %s and o.id <> t.id and o.visible "
            "and o.centroid is not null order by o.centroid <=> t.centroid limit %s", (topic_id, k))
        return [r[0] for r in cur.fetchall()]


def run(conn, xai: XAI, budget: Budget, github_token: str = "", now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    done, failed = [], []
    client = httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": USER_AGENT})
    picked = pick_topics(conn, now)
    if isinstance(xai, XAI):   # paid tokens: keep the paid provider at the top 10, as before
        picked = [t for t in picked if t.get("rank", 1) <= PAID_TAKES_TOP]
    for topic in picked[:PER_RUN]:
        if not budget.can_spend(0.3):
            break
        spent_before = budget.spent
        try:
            items = topic_items(conn, topic["id"])
            sources = build_sources(items)
            for s in sources:
                if s.kind in ("origin", "primary"):
                    s.text = fetch_primary_text(s, client, github_token)
            keywords = sorted({w for it in items for w in re.findall(r"[A-Za-z][\w.-]{3,}", it.title or "")})[:8]
            sources += community_takes(client, items)
            if isinstance(xai, XAI):            # paid X Search only when xAI is the configured LLM
                sources += x_takes(xai, budget, topic["name"], topic.get("one_liner"), keywords, now - timedelta(days=7))
            out = generate(xai, budget, topic, sources)
            if out is None:
                raise ValueError("no valid explainer JSON")
            save(conn, topic["id"], sources, out, budget.spent - spent_before, related_topics(conn, topic["id"]),
                 getattr(xai, "model", "grok-4.3"))
            conn.commit()
            done.append(topic["slug"])
        except Exception as exc:  # one topic failing must not stop the others
            conn.rollback()
            log.exception("explainer failed for %s", topic["slug"])
            failed.append(f"{topic['slug']}: {exc}"[:200])
            if llm_unavailable(exc):     # the free tier is overloaded: retrying each topic only burns minutes
                break
    return {"explained": done, "failed": failed, "cost_usd": round(budget.spent, 4)}


def llm_unavailable(exc: BaseException | str) -> bool:
    """The LLM provider was rate-limited or down: an outside condition, not a broken key or bad output."""
    return "rate-limited" in str(exc)
