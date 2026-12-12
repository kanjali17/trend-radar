"""Free Signal source: comments on a topic's Hacker News threads, with each commenter's karma.

Algolia's items endpoint returns a whole comment tree in one call. HN user profiles (karma,
account age, about) come from the official Firebase API and are cached like X authors.
"""
from __future__ import annotations

from datetime import datetime, timezone

import httpx

from ..voices import Author, Post
from .base import parse_ts, strip_html

ITEM_TREE = "https://hn.algolia.com/api/v1/items/{}"
USER = "https://hacker-news.firebaseio.com/v0/user/{}.json"


def parse_tree(payload: dict, limit: int = 40) -> list[dict]:
    """Top-level and second-level comments, in the order HN ranks them."""
    out: list[dict] = []

    def walk(node: dict, depth: int) -> None:
        for c in node.get("children") or []:
            if len(out) >= limit:
                return
            text = strip_html(c.get("text") or "")
            if c.get("type") == "comment" and c.get("author") and text:
                out.append({"id": str(c["id"]), "author": c["author"], "text": text,
                            "posted_at": parse_ts(c.get("created_at_i") or c.get("created_at"))})
            if depth < 1:
                walk(c, depth + 1)

    walk(payload, 0)
    return out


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
    return parse_tree(resp.json(), limit)


def user(client: httpx.Client, handle: str) -> Author | None:
    resp = client.get(USER.format(handle))
    resp.raise_for_status()
    return parse_user(resp.json())


def to_posts(raw: list[dict], authors: dict[str, Author]) -> list[Post]:
    import re

    out = []
    for r in raw:
        a = authors.get(r["author"])
        if not a:
            continue
        links = re.findall(r"https?://[^\s)\]]+", r["text"])
        out.append(Post(source="hn", external_id=r["id"], url=f"https://news.ycombinator.com/item?id={r['id']}",
                        text=r["text"], author=a, links=links, posted_at=r["posted_at"]))
    return out
