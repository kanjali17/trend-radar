"""Breakout candidates from Hacker News (free, no key).

A "small account" on HN is a low-karma user. The breakout ratio compares a story's points +
comments with the author's usual: the median of their earlier stories (Algolia author search).
`author_followers` holds the author's karma (Firebase user API), shown as karma in the UI.
"""
from __future__ import annotations

import statistics
from datetime import datetime, timedelta

import httpx

from ..models import Item
from .hn import parse

SEARCH = "https://hn.algolia.com/api/v1/search_by_date"
AUTHOR = "https://hn.algolia.com/api/v1/search"
USER = "https://hacker-news.firebaseio.com/v0/user/{}.json"
MIN_POINTS = 80
MAX_CANDIDATES = 15


def fetch_hn_breakouts(client: httpx.Client, now: datetime) -> tuple[list[Item], dict[str, float]]:
    since = int((now - timedelta(hours=24)).timestamp())
    r = client.get(SEARCH, params={"tags": "story", "hitsPerPage": 100,
                                   "numericFilters": f"created_at_i>{since},points>={MIN_POINTS}"})
    r.raise_for_status()
    items = sorted(parse(r.json()), key=lambda it: -((it.score or 0) + (it.comments or 0)))[:MAX_CANDIDATES]
    medians: dict[str, float] = {}
    karma: dict[str, int | None] = {}
    for it in items:
        a = it.author or ""
        if a and a not in karma:
            try:
                karma[a] = (client.get(USER.format(a)).json() or {}).get("karma")
                hist = client.get(AUTHOR, params={"tags": f"story,author_{a}", "hitsPerPage": 50}).json()
                past = [(h.get("points") or 0) + (h.get("num_comments") or 0)
                        for h in hist.get("hits", []) if str(h.get("objectID")) != it.external_id]
                if len(past) >= 3:
                    medians[a] = statistics.median(past)
            except (httpx.HTTPError, ValueError):
                karma[a] = None
        it.author_followers = karma.get(a)
    return items, {it.external_id: medians[it.author] for it in items if it.author in medians}
