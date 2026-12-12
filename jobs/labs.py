"""From the labs: official posts from big tech and AI companies, once a day.

One X recent search over a fixed list of official accounts, so company news is never missed even
when it has not become a multi-source trend yet. These are primary sources (the company itself),
so they skip the voice filter; only near-empty posts are dropped.
Cost: at most LAB_MAX posts a day ($0.005 each), plus a profile read per account every 30 days.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta

from .budget import Budget
from .fetchers import x_search

log = logging.getLogger("labs")

# Official accounts only; handle (as on X) -> company shown in the app and used for "your companies".
# Add an account only with a link to the company's own site naming it, in the PR description.
LAB_ACCOUNTS: dict[str, str] = {
    "AnthropicAI": "Anthropic",
    "OpenAI": "OpenAI",
    "OpenAIDevs": "OpenAI",
    "GoogleDeepMind": "Google",
    "GoogleAI": "Google",
    "AIatMeta": "Meta",
    "Microsoft": "Microsoft",
    "Apple": "Apple",
    "nvidia": "Nvidia",
    "awscloud": "Amazon",
    "xai": "xAI",
    "MistralAI": "Mistral",
    "deepseek_ai": "DeepSeek",
    "Alibaba_Qwen": "Alibaba",
    "huggingface": "Hugging Face",
    "github": "GitHub",
}
COMPANY_BY_HANDLE = {h.lower(): c for h, c in LAB_ACCOUNTS.items()}
# Two searches so busy platform accounts (AWS, Microsoft, GitHub...) can't fill every slot and push an
# Anthropic or OpenAI post out. Same total cap; X bills per post, so the split costs nothing extra.
AI_LABS = ("AnthropicAI", "OpenAI", "OpenAIDevs", "GoogleDeepMind", "AIatMeta", "xai", "MistralAI",
           "deepseek_ai", "Alibaba_Qwen", "huggingface")
PLATFORMS = tuple(h for h in LAB_ACCOUNTS if h not in AI_LABS)
LAB_MAX = 40
PER_QUERY = LAB_MAX // 2
WINDOW = timedelta(hours=26)        # daily cron, but Actions often starts late: overlap rather than gap
MIN_CHARS = 40


def build_lab_query(handles=None) -> str:
    """(from:A OR from:B ...) plus the usual filters. Handles are [A-Za-z0-9_], so no quoting needed."""
    hs = list(handles or LAB_ACCOUNTS)
    q = "(" + " OR ".join(f"from:{h}" for h in hs) + ")" + x_search.FILTERS
    if len(q) > x_search.QUERY_MAX:
        raise ValueError("lab query too long; split LAB_ACCOUNTS")
    return q


def worst_case() -> float:
    return LAB_MAX * x_search.PRICE_POST + len(LAB_ACCOUNTS) * x_search.PRICE_USER


def keep(text: str) -> bool:
    """Drop posts with nothing to read once links and mentions are stripped (emoji-only, "🎉", a bare link)."""
    body = re.sub(r"https?://\S+|@\w+|#", "", text or "").strip()
    return len(body) >= MIN_CHARS


def save(conn, posts: list[dict], handles: dict[str, str]) -> int:
    n = 0
    with conn.cursor() as cur:
        for p in posts:
            handle = handles.get(p["author_id"])
            company = COMPANY_BY_HANDLE.get((handle or "").lower())
            if not company or not keep(p["text"]):
                continue
            cur.execute(
                "insert into lab_posts (external_id, company, handle, url, text, links, likes, reposts, replies, posted_at) "
                "values (%s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s) "
                "on conflict (external_id) do update set likes = excluded.likes, reposts = excluded.reposts, "
                "replies = excluded.replies, captured_at = now()",
                (p["id"], company, handle, f"https://x.com/{handle}/status/{p['id']}", p["text"].replace("\x00", ""),
                 json.dumps(p["links"]), p["likes"], p["reposts"], p["replies"], p["posted_at"]))
            n += 1
    return n


def run(conn, xs: x_search.XSearch, budget: Budget, now: datetime, cached_authors, save_authors) -> int:
    """Fetch and store the last day of official posts. Returns how many were stored."""
    if not budget.can_spend(worst_case()):
        log.warning("labs: over budget; skipping")
        return 0
    raw = []
    for group in (AI_LABS, PLATFORMS):
        raw += xs.search(build_lab_query(group), now - WINDOW, PER_QUERY)
    raw = list({r["id"]: r for r in raw}.values())        # one row per post, even if both searches return it
    ids = sorted({r["author_id"] for r in raw if r["author_id"]})
    authors = cached_authors(conn, "x", ids, now)
    missing = [i for i in ids if i not in authors]
    if missing:
        fresh = xs.users(missing)
        save_authors(conn, "x", fresh, now)
        conn.commit()
        authors.update(fresh)
    n = save(conn, raw, {aid: a.handle for aid, a in authors.items()})
    conn.commit()
    log.info("labs: stored %d of %d official posts", n, len(raw))
    return n
