"""Reddit top posts of the day from the AI subreddits.

Uses the official OAuth API (app-only, client credentials) when REDDIT_CLIENT_ID
and REDDIT_CLIENT_SECRET are set. Without them it falls back to the public
`.json` listing, which is rate limited and may be blocked from cloud IPs.
"""
from __future__ import annotations

import logging

import httpx

from ..config import SUBREDDITS, Settings
from ..models import Item
from .base import get, make_client, parse_ts

log = logging.getLogger(__name__)
TOKEN_URL = "https://www.reddit.com/api/v1/access_token"


def parse(payload: dict) -> list[Item]:
    items = []
    for child in payload.get("data", {}).get("children", []):
        d = child.get("data", {})
        if d.get("stickied") or d.get("over_18"):
            continue
        permalink = f"https://www.reddit.com{d.get('permalink', '')}"
        body = d.get("selftext") or ""
        link = d.get("url_overridden_by_dest") or d.get("url") or ""
        if link and "reddit.com" not in link:
            body = f"{link}\n{body}".strip()
        items.append(
            Item(
                source="reddit",
                external_id=str(d.get("name") or d.get("id")),
                url=permalink,
                title=d.get("title"),
                body=body or None,
                author=d.get("author"),
                score=d.get("score") or 0,
                comments=d.get("num_comments") or 0,
                posted_at=parse_ts(d.get("created_utc")),
            )
        )
    return items


def _token(settings: Settings) -> str:
    resp = httpx.post(
        TOKEN_URL,
        auth=(settings.reddit_client_id, settings.reddit_client_secret),
        data={"grant_type": "client_credentials"},
        headers={"User-Agent": settings.reddit_user_agent},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


def fetch_reddit(settings: Settings) -> list[Item]:
    if settings.reddit_client_id and settings.reddit_client_secret:
        base = "https://oauth.reddit.com"
        headers = {
            "Authorization": f"Bearer {_token(settings)}",
            "User-Agent": settings.reddit_user_agent,
        }
    else:
        log.warning("Reddit OAuth keys not set; using the public JSON listing")
        base = "https://www.reddit.com"
        headers = {"User-Agent": settings.reddit_user_agent}

    items: list[Item] = []
    with make_client(headers) as client:
        for sub in SUBREDDITS:
            suffix = "" if base.startswith("https://oauth") else ".json"
            resp = get(
                client,
                f"{base}/r/{sub}/top{suffix}",
                params={"t": "day", "limit": 50, "raw_json": 1},
                settings=settings,
                dump_name=f"reddit_{sub}.json",
            )
            items.extend(parse(resp.json()))
    return items
