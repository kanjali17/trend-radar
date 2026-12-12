"""Hacker News via the Algolia search API (stories from the last 48 hours).

Algolia returns points and comment counts in one call, so we don't need to walk
Firebase item-by-item. Non-tech stories are filtered with a keyword list.
"""
from __future__ import annotations

import re
from datetime import timedelta

from ..config import HN_MIN_POINTS, Settings
from ..models import Item
from .base import get, make_client, parse_ts, utcnow

ALGOLIA = "https://hn.algolia.com/api/v1/search_by_date"

_TECH = re.compile(
    r"\b(ai|a\.i\.|llms?|gpt|claude|gemini|grok|llama|mistral|qwen|deepseek|openai|anthropic|"
    r"model|models|neural|transformer|agent|agents|agentic|diffusion|inference|training|"
    r"fine-?tun\w*|embedding\w*|rag|vector|gpu|gpus|cuda|nvidia|tpu|chip|robot\w*|"
    r"machine learning|ml|deep learning|dataset|benchmark|open[- ]source|open[- ]weights?|"
    r"python|rust|typescript|javascript|compiler|kernel|database|postgres|sqlite|"
    r"show hn|launch hn|api|sdk|framework|library|cli|github|copilot|cursor|coding|"
    # the tech industry: big companies, platforms, chips, security, startups
    # (words with a common non-tech meaning, like "windows", "cloud" or "arm", are left out)
    r"apple|google|alphabet|microsoft|meta(?!-)|facebook|aws|azure|nvidia|amd|tsmc|"
    r"samsung|qualcomm|xai|mistral|perplexity|cohere|ibm|oracle|salesforce|"
    r"iphone|ipad|macos|ios|android|linux|firefox|browsers?|semiconductors?|"
    r"software|startups?|y combinator|vulnerabilit\w*|cve|malware|ransomware|"
    r"open ?ai|chatgpt|codex|gpu|datacenters?|data centers?|antitrust|ftc|eu ai act)\b",
    re.I,
)
_TECH_DOMAINS = ("github.com", "arxiv.org", "huggingface.co")


def is_tech(title: str, url: str) -> bool:
    return bool(_TECH.search(title or "")) or any(d in (url or "") for d in _TECH_DOMAINS)


def parse(payload: dict) -> list[Item]:
    items = []
    for hit in payload.get("hits", []):
        title = hit.get("title") or ""
        object_id = str(hit.get("objectID"))
        discussion = f"https://news.ycombinator.com/item?id={object_id}"
        link = hit.get("url") or discussion
        if not is_tech(title, link):
            continue
        body = hit.get("story_text") or ""
        if hit.get("url"):
            body = f"{hit['url']}\n{body}".strip()
        items.append(
            Item(
                source="hn",
                external_id=object_id,
                url=discussion,
                title=title,
                body=body or None,
                author=hit.get("author"),
                score=hit.get("points") or 0,
                comments=hit.get("num_comments") or 0,
                posted_at=parse_ts(hit.get("created_at_i") or hit.get("created_at")),
            )
        )
    return items


def fetch_hn(settings: Settings) -> list[Item]:
    since = int((utcnow() - timedelta(hours=48)).timestamp())
    items: list[Item] = []
    with make_client() as client:
        for page in range(5):
            resp = get(
                client,
                ALGOLIA,
                params={
                    "tags": "story",
                    "numericFilters": f"created_at_i>{since},points>={HN_MIN_POINTS}",
                    "hitsPerPage": 200,
                    "page": page,
                },
                settings=settings,
                dump_name=f"hn_page{page}.json",
            )
            payload = resp.json()
            items.extend(parse(payload))
            if page + 1 >= payload.get("nbPages", 0):
                break
    return items
