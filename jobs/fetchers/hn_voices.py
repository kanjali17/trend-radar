"""Free Signal source: comments on a topic's Hacker News threads, with each commenter's karma.

Algolia's items endpoint returns a whole comment tree in one call. HN user profiles (karma,
account age, about) come from the official Firebase API and are cached like X authors.
"""
from __future__ import annotations

import html
import re
from datetime import datetime, timezone

import httpx

from ..voices import Author, Post
from .base import parse_ts, strip_html

ITEM_TREE = "https://hn.algolia.com/api/v1/items/{}"
USER = "https://hacker-news.firebaseio.com/v0/user/{}.json"
STORY = "https://hacker-news.firebaseio.com/v0/item/{}.json"
_HREF = re.compile(r'href="([^"]+)"')


def _row(c: dict) -> dict | None:
    raw = c.get("text") or ""
    text = strip_html(raw)
    if c.get("type") != "comment" or not c.get("author") or not text:
        return None
    # HN shortens long link text with "..."; the href keeps the full URL.
    links = [html.unescape(h) for h in _HREF.findall(raw)] or re.findall(r"https?://[^\s)\]]+", text)
    return {"id": str(c["id"]), "author": c["author"], "text": text, "links": links,
            "posted_at": parse_ts(c.get("created_at_i") or c.get("created_at"))}


def parse_tree(payload: dict, rank: list | None = None, limit: int = 40, replies_per_thread: int = 2) -> list[dict]:
    """Top-level comments in HN's ranked order (Algolia returns them oldest first, so `rank` is the
    story's `kids` list from the HN API), then up to `replies_per_thread` direct replies to each."""
    order = {str(k): i for i, k in enumerate(rank or [])}
    tops = sorted(payload.get("children") or [], key=lambda c: order.get(str(c.get("id")), len(order)))
    out = [r for r in map(_row, tops) if r]
    for c in tops:
        out += [r for r in map(_row, (c.get("children") or [])[:replies_per_thread]) if r]
    return out[:limit]


def parse_user(payload: dict | None) -> Author | None:
    if not payload or not payload.get("id"):
        return None
    created = payload.get("created")
    return Author(source="hn", handle=payload["id"], bio=strip_html(payload.get("about") or ""),
                  karma=payload.get("karma"),
                  created_at=datetime.fromtimestamp(created, timezone.utc) if created else None)


def comments(client: httpx.Client, story_id: str, limit: int = 40) -> list[dict]:
    resp = client.get(ITEM_TREE.format(story_id))
    resp.raise_for_status()
    story = client.get(STORY.format(story_id))
    rank = (story.json() or {}).get("kids") if story.status_code == 200 else None
    return parse_tree(resp.json(), rank, limit)


def user(client: httpx.Client, handle: str) -> Author | None:
    resp = client.get(USER.format(handle))
    resp.raise_for_status()
    return parse_user(resp.json())


def to_posts(raw: list[dict], authors: dict[str, Author]) -> list[Post]:
    out = []
    for r in raw:
        a = authors.get(r["author"])
        if not a:
            continue
        out.append(Post(source="hn", external_id=r["id"], url=f"https://news.ycombinator.com/item?id={r['id']}",
                        text=r["text"], author=a, links=r.get("links", []), posted_at=r["posted_at"]))
    return out
