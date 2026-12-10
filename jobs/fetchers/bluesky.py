"""Breakout candidates from Bluesky (free; needs a Bluesky handle + app password).

Bluesky's public search endpoint now answers 403 without a login, so we create a session with
an app password (Settings → Privacy and security → App passwords) and search through the PDS.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta

import httpx

from ..models import Item
from .base import parse_ts

PDS = "https://bsky.social/xrpc"
QUERIES = ["AI model", "LLM", "open source model", "open weights", "AI agents", "machine learning"]
MAX_PER_QUERY = 25


def creds() -> tuple[str, str] | None:
    h, p = os.environ.get("BLUESKY_HANDLE", ""), os.environ.get("BLUESKY_APP_PASSWORD", "")
    return (h, p) if h and p else None


def parse(posts: list[dict], profiles: dict[str, dict]) -> list[Item]:
    items = []
    for p in posts:
        a = p.get("author") or {}
        rec = p.get("record") or {}
        rkey = (p.get("uri") or "").rsplit("/", 1)[-1]
        handle = a.get("handle") or a.get("did")
        links = []
        for f in rec.get("facets") or []:
            for feat in f.get("features") or []:
                if feat.get("uri"):
                    links.append(feat["uri"])
        ext = (p.get("embed") or {}).get("external") or {}
        if ext.get("uri"):
            links.append(ext["uri"])
        text = rec.get("text") or ""
        body = "\n".join([text] + list(dict.fromkeys(links)))
        items.append(Item(
            source="bsky", external_id=p.get("uri"), url=f"https://bsky.app/profile/{handle}/post/{rkey}",
            title=text[:200], body=body, author=handle,
            author_followers=(profiles.get(a.get("did")) or {}).get("followersCount"),
            likes=p.get("likeCount", 0), reposts=(p.get("repostCount", 0) or 0) + (p.get("quoteCount", 0) or 0),
            comments=p.get("replyCount", 0), posted_at=parse_ts(rec.get("createdAt") or p.get("indexedAt")),
        ))
    return items


def fetch_bluesky(client: httpx.Client, now: datetime, handle: str, app_password: str) -> list[Item]:
    s = client.post(f"{PDS}/com.atproto.server.createSession", json={"identifier": handle, "password": app_password})
    s.raise_for_status()
    auth = {"Authorization": f"Bearer {s.json()['accessJwt']}"}
    since = (now - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    posts: dict[str, dict] = {}
    for q in QUERIES:
        r = client.get(f"{PDS}/app.bsky.feed.searchPosts", headers=auth,
                       params={"q": q, "sort": "top", "since": since, "limit": MAX_PER_QUERY, "lang": "en"})
        if r.status_code == 200:
            for p in r.json().get("posts", []):
                posts[p["uri"]] = p
    dids = list({p["author"]["did"] for p in posts.values() if p.get("author")})
    profiles: dict[str, dict] = {}
    for i in range(0, len(dids), 25):
        r = client.get(f"{PDS}/app.bsky.actor.getProfiles", headers=auth, params=[("actors", d) for d in dids[i:i + 25]])
        if r.status_code == 200:
            profiles.update({p["did"]: p for p in r.json().get("profiles", [])})
    return parse(list(posts.values()), profiles)
