"""arXiv: newest submissions in the AI categories (Atom feed)."""
from __future__ import annotations

import xml.etree.ElementTree as ET

from ..config import ARXIV_CATEGORIES, Settings
from ..models import Item
from .base import get, make_client, parse_ts

API = "https://export.arxiv.org/api/query"
NS = {"a": "http://www.w3.org/2005/Atom"}


def parse(xml_text: str | bytes) -> list[Item]:
    root = ET.fromstring(xml_text)
    items = []
    for entry in root.findall("a:entry", NS):
        abs_url = (entry.findtext("a:id", default="", namespaces=NS) or "").strip()
        if "/abs/" not in abs_url:
            continue
        arxiv_id = abs_url.rsplit("/abs/", 1)[1]
        base_id = arxiv_id.split("v")[0]
        authors = [a.findtext("a:name", default="", namespaces=NS) for a in entry.findall("a:author", NS)]
        title = " ".join((entry.findtext("a:title", default="", namespaces=NS) or "").split())
        summary = " ".join((entry.findtext("a:summary", default="", namespaces=NS) or "").split())
        items.append(
            Item(
                source="arxiv",
                external_id=base_id,
                url=f"https://arxiv.org/abs/{base_id}",
                title=title,
                body=summary or None,
                author=authors[0] if authors else None,
                posted_at=parse_ts(entry.findtext("a:published", default=None, namespaces=NS)),
            )
        )
    return items


def fetch_arxiv(settings: Settings) -> list[Item]:
    query = " OR ".join(f"cat:{c}" for c in ARXIV_CATEGORIES)
    with make_client() as client:
        resp = get(
            client,
            API,
            params={
                "search_query": query,
                "sortBy": "submittedDate",
                "sortOrder": "descending",
                "max_results": 300,
            },
            settings=settings,
            dump_name="arxiv.xml",
        )
    return parse(resp.content)
