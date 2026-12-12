"""Per-topic posts from the official X API v2 (pay-per-use), for the Signal.

Two calls per topic, so author profiles can be cached:
  1. recent search for the topic, without user expansions ($0.005 per post);
  2. user lookup only for authors not cached in the last 30 days ($0.010 per user).
Asking for expansions would buy every author again on every run.
Endpoints: https://docs.x.com/x-api/posts/search-recent-posts, https://docs.x.com/x-api/users/get-users-by-ids
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta

import httpx

from ..voices import Author, Post
from .base import parse_ts

SEARCH = "https://api.x.com/2/tweets/search/recent"
USERS = "https://api.x.com/2/users"
PRICE_POST, PRICE_USER = 0.005, 0.010
QUERY_MAX = 512
AUTHOR_TTL = timedelta(days=30)
FILTERS = " -is:retweet -is:reply lang:en"


def build_query(name: str, keywords: list[str] | None = None) -> str:
    """("Topic name" OR kw1 OR kw2 ...) plus filters, kept under the API's query length limit.
    Multi-word terms are quoted; terms shorter than 3 chars are dropped (too noisy)."""
    terms: list[str] = []
    for t in [name, *(keywords or [])]:
        t = re.sub(r'["()]', "", (t or "")).strip()
        if len(t) < 3 or t.lower() in (x.lower().strip('"') for x in terms):
            continue
        terms.append(f'"{t}"' if " " in t or "-" in t else t)
    q = ""
    for i in range(len(terms), 0, -1):
        q = "(" + " OR ".join(terms[:i]) + ")" + FILTERS
        if len(q) <= QUERY_MAX:
            break
    return q


def parse_posts(payload: dict) -> list[dict]:
    """Search payload -> raw post dicts with author_id; authors are resolved separately."""
    out = []
    for t in payload.get("data") or []:
        m = t.get("public_metrics") or {}
        links = [u.get("expanded_url") for u in ((t.get("entities") or {}).get("urls") or []) if u.get("expanded_url")]
        out.append({
            "id": str(t["id"]), "author_id": str(t.get("author_id") or ""), "text": t.get("text") or "",
            "likes": m.get("like_count", 0) or 0,
            "reposts": (m.get("retweet_count", 0) or 0) + (m.get("quote_count", 0) or 0),
            "replies": m.get("reply_count", 0) or 0,
            "links": [u for u in links if not u.startswith(("https://x.com/", "https://twitter.com/"))],
            "posted_at": parse_ts(t.get("created_at")),
        })
    return out


def parse_users(payload: dict) -> dict[str, Author]:
    out = {}
    for u in payload.get("data") or []:
        m = u.get("public_metrics") or {}
        out[str(u["id"])] = Author(
            source="x", handle=u.get("username") or str(u["id"]), name=u.get("name"), bio=u.get("description"),
            followers=m.get("followers_count"), following=m.get("following_count"), listed=m.get("listed_count"),
            created_at=parse_ts(u.get("created_at")), verified_type=u.get("verified_type"),
        )
    return out


class XSearch:
    """Thin client. `spent` adds up what this instance was billed (before X's same-day dedup)."""

    def __init__(self, bearer: str, client: httpx.Client | None = None):
        self.client = client or httpx.Client(timeout=30)
        self.headers = {"Authorization": f"Bearer {bearer}"}
        self.spent = 0.0

    def _get(self, url: str, params: dict) -> dict:
        resp = self.client.get(url, headers=self.headers, params=params)
        if resp.status_code >= 400:
            raise RuntimeError(f"X API {resp.status_code}: {resp.text[:300]}")
        return resp.json()

    def search(self, query: str, since: datetime, max_results: int = 25) -> list[dict]:
        payload = self._get(SEARCH, {
            "query": query, "max_results": max(10, min(100, max_results)), "sort_order": "relevancy",
            "start_time": since.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "tweet.fields": "public_metrics,created_at,author_id,entities",
        })
        posts = parse_posts(payload)
        self.spent += len(posts) * PRICE_POST
        return posts

    def users(self, ids: list[str]) -> dict[str, Author]:
        out: dict[str, Author] = {}
        for i in range(0, len(ids), 100):
            payload = self._get(USERS, {"ids": ",".join(ids[i:i + 100]),
                                        "user.fields": "created_at,description,public_metrics,verified_type,username,name"})
            got = parse_users(payload)
            self.spent += len(got) * PRICE_USER
            out.update(got)
        return out


def to_posts(raw: list[dict], authors: dict[str, Author]) -> list[Post]:
    """Join posts with their authors. Posts whose author could not be looked up are skipped:
    without an account there is nothing to judge credibility on."""
    out = []
    for r in raw:
        a = authors.get(r["author_id"])
        if not a:
            continue
        out.append(Post(source="x", external_id=r["id"], url=f"https://x.com/{a.handle}/status/{r['id']}",
                        text=r["text"], author=a, likes=r["likes"], reposts=r["reposts"], replies=r["replies"],
                        links=r["links"], posted_at=r["posted_at"]))
    return out


def estimate(n_topics: int, per_topic: int, new_author_share: float = 0.6) -> float:
    """Worst-case-ish cost of one run, used for the budget check before spending."""
    posts = n_topics * per_topic
    return posts * PRICE_POST + posts * new_author_share * PRICE_USER
