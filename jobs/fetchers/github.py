"""GitHub repos created in the last 7 days, sorted by stars (no official Trending API)."""
from __future__ import annotations

from datetime import timedelta

from ..config import GITHUB_MIN_STARS, Settings
from ..models import Item
from .base import get, make_client, parse_ts, utcnow

SEARCH = "https://api.github.com/search/repositories"


def parse(payload: dict) -> list[Item]:
    items = []
    for repo in payload.get("items", []):
        topics = repo.get("topics") or []
        body = repo.get("description") or ""
        if topics:
            body = f"{body}\nTopics: {', '.join(topics)}".strip()
        if repo.get("homepage"):
            body = f"{body}\n{repo['homepage']}".strip()
        items.append(
            Item(
                source="github",
                external_id=repo["full_name"],
                url=repo["html_url"],
                title=repo["full_name"],
                body=body or None,
                author=(repo.get("owner") or {}).get("login"),
                stars=repo.get("stargazers_count") or 0,
                comments=repo.get("open_issues_count") or 0,
                posted_at=parse_ts(repo.get("created_at")),
            )
        )
    return items


def fetch_github(settings: Settings) -> list[Item]:
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"
    created = (utcnow() - timedelta(days=7)).date().isoformat()
    items: list[Item] = []
    with make_client(headers) as client:
        for page in (1, 2):
            resp = get(
                client,
                SEARCH,
                params={
                    "q": f"created:>={created} stars:>={GITHUB_MIN_STARS}",
                    "sort": "stars",
                    "order": "desc",
                    "per_page": 100,
                    "page": page,
                },
                settings=settings,
                dump_name=f"github_page{page}.json",
            )
            batch = parse(resp.json())
            items.extend(batch)
            if len(batch) < 100:
                break
    return items
