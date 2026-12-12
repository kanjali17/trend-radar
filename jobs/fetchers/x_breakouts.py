"""Candidate breakout posts from the official X API v2 recent search (pay-per-use).

Costs (Dec 2026): $0.005 per post read, $0.010 per user read. One run reads MAX_RESULTS posts
plus their authors via expansions, so about 25 × ($0.005 + $0.010) ≈ $0.38.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import httpx

from ..models import Item
from .base import parse_ts

SEARCH = "https://api.x.com/2/tweets/search/recent"
MAX_RESULTS = int(os.environ.get("X_MAX_RESULTS", "25"))
PRICE_POST, PRICE_USER = 0.005, 0.010
# Tech-wide, not just AI, and no has:links: a small creator's text-only post (a proof sketch, a
# first-hand account) is exactly the kind of breakout worth catching. Ranked afterwards by breakout ratio.
QUERY = (
    '(AI OR LLM OR GPT OR "open source" OR "open weights" OR "AI agents" OR OpenAI OR Anthropic OR Claude OR '
    'Gemini OR Grok OR DeepSeek OR Nvidia OR "AI chips" OR semiconductor OR "tech startup" OR "AI startup" OR '
    '"tech layoffs" OR robotics OR conjecture OR theorem OR "machine learning") '
    "-is:retweet -is:reply -is:quote lang:en"
)


def parse(payload: dict) -> list[Item]:
    users = {u["id"]: u for u in (payload.get("includes") or {}).get("users", [])}
    items = []
    for t in payload.get("data", []):
        u = users.get(t.get("author_id"), {})
        m = t.get("public_metrics") or {}
        links = [x.get("expanded_url") for x in ((t.get("entities") or {}).get("urls") or []) if x.get("expanded_url")]
        handle = u.get("username") or t.get("author_id")
        body = t.get("text") or ""
        if links:
            body = body + "\n" + "\n".join(links)
        items.append(Item(
            source="x",
            external_id=str(t["id"]),
            url=f"https://x.com/{handle}/status/{t['id']}",
            title=(t.get("text") or "")[:200],
            body=body,
            author=handle,
            author_followers=(u.get("public_metrics") or {}).get("followers_count"),
            likes=m.get("like_count", 0),
            reposts=(m.get("retweet_count", 0) or 0) + (m.get("quote_count", 0) or 0),
            comments=m.get("reply_count", 0),
            views=m.get("impression_count"),
            posted_at=parse_ts(t.get("created_at")),
        ))
    return items


def fetch_x(bearer: str, now: datetime | None = None, client: httpx.Client | None = None) -> tuple[list[Item], float]:
    now = now or datetime.now(timezone.utc)
    client = client or httpx.Client(timeout=30)
    resp = client.get(SEARCH, headers={"Authorization": f"Bearer {bearer}"}, params={
        "query": QUERY,
        "max_results": MAX_RESULTS,
        "sort_order": "relevancy",
        "start_time": (now - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tweet.fields": "public_metrics,created_at,author_id,entities",
        "expansions": "author_id",
        "user.fields": "public_metrics,username,name",
    })
    if resp.status_code >= 400:
        raise RuntimeError(f"X API {resp.status_code}: {resp.text[:300]}")
    payload = resp.json()
    items = parse(payload)
    n_users = len((payload.get("includes") or {}).get("users", []))
    return items, len(items) * PRICE_POST + n_users * PRICE_USER
