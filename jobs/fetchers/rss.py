"""Lab blogs and newsletters (RSS 2.0 or Atom), the "where it started" source.

Closed-model launches (a new GPT, Gemini or Claude) have no repo, model card or paper, so
without this fetcher they only reach us through HN and Reddit, and stay hidden by the
two-source rule whenever Reddit is down. A lab's own announcement post is the origin source
the spec asks for; it shares its URL with the HN story that links to it (links.url_key).
"""
from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET
from datetime import timedelta, timezone
from email.utils import parsedate_to_datetime

from ..config import RSS_FEEDS, Settings
from ..models import Item
from .base import get, make_client, parse_ts, strip_html, utcnow

log = logging.getLogger(__name__)
ATOM = "{http://www.w3.org/2005/Atom}"
DC = "{http://purl.org/dc/elements/1.1/}"
MAX_AGE = timedelta(hours=72)
_HREF = re.compile(r'href="(https?://[^"]+)"')
# Labs write "GPT‑6.3" with a non-breaking hyphen; HN titles use a plain one.
_HYPHENS = str.maketrans({"‐": "-", "‑": "-", "­": ""})


def _text(el: ET.Element | None) -> str:
    return " ".join((el.text or "").split()).translate(_HYPHENS) if el is not None else ""


def _date(value: str):
    if not value:
        return None
    try:
        dt = parsedate_to_datetime(value)            # RSS 2.0: RFC 822
    except (TypeError, ValueError):
        return parse_ts(value)                       # Atom: ISO 8601
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)   # "-0000" or no zone


def parse(xml_text: str | bytes, site: str) -> list[Item]:
    root = ET.fromstring(xml_text)
    items = []
    for entry in root.iter("item"):                  # RSS 2.0
        link = _text(entry.find("link")) or _text(entry.find("guid"))
        items.append(_item(site, link, _text(entry.find("title")),
                           entry.findtext("description") or "",
                           _text(entry.find(f"{DC}creator")),
                           _date(_text(entry.find("pubDate")))))
    for entry in root.iter(f"{ATOM}entry"):          # Atom
        link_el = next((ln for ln in entry.findall(f"{ATOM}link")
                        if ln.get("rel", "alternate") == "alternate"), entry.find(f"{ATOM}link"))
        link = link_el.get("href", "") if link_el is not None else ""
        summary = entry.findtext(f"{ATOM}summary") or entry.findtext(f"{ATOM}content") or ""
        items.append(_item(site, link, _text(entry.find(f"{ATOM}title")), summary,
                           _text(entry.find(f"{ATOM}author/{ATOM}name")),
                           _date(_text(entry.find(f"{ATOM}published")) or _text(entry.find(f"{ATOM}updated")))))
    return [it for it in items if it.url and it.title]


def _item(site: str, link: str, title: str, summary: str, author: str, posted) -> Item:
    # Keep the post's own links after the text: a link-blog entry points at the launch post,
    # and a lab post at its repo or paper. links.keys_for reads them from the body.
    hrefs = list(dict.fromkeys(_HREF.findall(summary)))[:5]
    text = " ".join(strip_html(summary).split()).translate(_HYPHENS)[:1000]
    body = "\n".join(filter(None, [text, " ".join(hrefs)]))
    return Item(source="rss", external_id=link.strip(), url=link.strip(), title=title,
                body=body or None, author=author or site, posted_at=posted)


def fetch_rss(settings: Settings) -> list[Item]:
    cutoff = utcnow() - MAX_AGE
    items: list[Item] = []
    failed = []
    with make_client() as client:
        for site, url in RSS_FEEDS:
            try:
                resp = get(client, url, settings=settings, dump_name=f"rss_{site}.xml")
                batch = parse(resp.content, site)
            except Exception as exc:  # one dead feed must not drop the others
                log.warning("RSS feed %s (%s) failed: %s", site, url, exc)
                failed.append(site)
                continue
            fresh = [it for it in batch if it.posted_at and it.posted_at >= cutoff]
            log.info("RSS %s: %d entries, %d from the last %dh", site, len(batch), len(fresh),
                     MAX_AGE.total_seconds() // 3600)
            items.extend(fresh)
    if failed and len(failed) == len(RSS_FEEDS):
        raise RuntimeError(f"every RSS feed failed: {failed}")
    return items
