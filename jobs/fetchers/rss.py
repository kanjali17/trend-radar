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

from ..config import CREATOR_FEEDS, NEWS_FEEDS, RSS_FEEDS, SITEMAP_FEEDS, Settings
from ..models import Item
from .base import get, make_client, parse_ts, strip_html, utcnow

log = logging.getLogger(__name__)
ATOM = "{http://www.w3.org/2005/Atom}"
DC = "{http://purl.org/dc/elements/1.1/}"
MAX_AGE = timedelta(hours=72)
_HREF = re.compile(r'href=["\']?(https?://[^"\'\s>]+)', re.I)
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


def parse(xml_text: str | bytes, site: str, source: str = "rss") -> list[Item]:
    root = ET.fromstring(xml_text)
    items = []
    for entry in root.iter("item"):                  # RSS 2.0
        link = _text(entry.find("link")) or _text(entry.find("guid"))
        items.append(_item(site, source, link, _text(entry.find("title")),
                           entry.findtext("description") or "",
                           _text(entry.find(f"{DC}creator")),
                           _date(_text(entry.find("pubDate")))))
    for entry in root.iter(f"{ATOM}entry"):          # Atom
        link_el = next((ln for ln in entry.findall(f"{ATOM}link")
                        if ln.get("rel", "alternate") == "alternate"), entry.find(f"{ATOM}link"))
        link = link_el.get("href", "") if link_el is not None else ""
        summary = entry.findtext(f"{ATOM}summary") or entry.findtext(f"{ATOM}content") or ""
        items.append(_item(site, source, link, _text(entry.find(f"{ATOM}title")), summary,
                           _text(entry.find(f"{ATOM}author/{ATOM}name")),
                           _date(_text(entry.find(f"{ATOM}published")) or _text(entry.find(f"{ATOM}updated")))))
    return [it for it in items if it.url and it.title]


def _item(site: str, source: str, link: str, title: str, summary: str, author: str, posted) -> Item:
    # Keep the post's own links after the text: a link-blog entry points at the launch post,
    # and a lab post at its repo or paper. links.keys_for reads them from the body.
    hrefs = list(dict.fromkeys(_HREF.findall(summary)))[:5]
    text = " ".join(strip_html(summary).split()).translate(_HYPHENS)[:1000]
    body = "\n".join(filter(None, [text, " ".join(hrefs)]))
    # A news item's author is the outlet (TechCrunch), which is what the Sources list shows.
    return Item(source=source, external_id=link.strip(), url=link.strip(), title=title, body=body or None,
                author=site if source == "news" else (author or site), posted_at=posted)


SITEMAP = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
MAX_PAGES_PER_SITE = 8
MAX_CHILD_SITEMAPS = 5
# A <meta> tag, reading quoted values whole (they may hold ">" or the other quote: "Anthropic's").
_META_TAG = re.compile(r"""<meta\b(?:[^>"']|"[^"]*"|'[^']*')*>""", re.I)
_ATTR = re.compile(r"""([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)


def child_sitemaps(xml_text: str | bytes) -> list[str]:
    """A sitemap index lists other sitemaps instead of pages."""
    root = ET.fromstring(xml_text)
    return [(s.findtext(f"{SITEMAP}loc") or "").strip() for s in root.iter(f"{SITEMAP}sitemap")]


def parse_sitemap(xml_text: str | bytes, prefix: str) -> list[tuple[str, object]]:
    """(url, lastmod) for sitemap entries under `prefix`, e.g. https://www.anthropic.com/news/.

    Entries with no lastmod are kept with None; the caller can't tell their age, so it skips them.
    """
    root = ET.fromstring(xml_text)
    out = []
    for u in root.iter(f"{SITEMAP}url"):
        loc = (u.findtext(f"{SITEMAP}loc") or "").strip()
        if loc.startswith(prefix) and loc.rstrip("/") != prefix.rstrip("/"):
            out.append((loc, parse_ts((u.findtext(f"{SITEMAP}lastmod") or "").strip())))
    return out


def parse_page(html_text: str, url: str, site: str, lastmod) -> Item | None:
    """A news page with no feed: title, description and publish date from its meta tags."""
    import html as _html

    meta = {}
    for tag in _META_TAG.findall(html_text):
        attrs = {k.lower(): dq or sq for k, dq, sq in _ATTR.findall(tag)}
        key = (attrs.get("property") or attrs.get("name") or "").lower()
        if key and "content" in attrs:
            meta.setdefault(key, attrs["content"])
    title = meta.get("og:title") or (m.group(1) if (m := _TITLE.search(html_text)) else "")
    title = " ".join(_html.unescape(title).split()).translate(_HYPHENS)
    title = re.sub(r"\s+[|\\\-–—]\s+" + re.escape(site) + r"$", "", title, flags=re.I)
    if not title:
        return None
    desc = _html.unescape(meta.get("og:description") or meta.get("description") or "")
    posted = parse_ts(meta.get("article:published_time")) or lastmod
    return _item(site, "rss", url, title, desc, "", posted)


def _fetch_sitemap(client, settings: Settings, site: str, url: str, prefix: str, cutoff) -> list[Item]:
    resp = get(client, url, settings=settings, dump_name=f"sitemap_{site}.xml")
    entries = parse_sitemap(resp.content, prefix)
    for child in child_sitemaps(resp.content)[:MAX_CHILD_SITEMAPS]:
        entries += parse_sitemap(get(client, child, settings=settings).content, prefix)
    recent = sorted(((loc, lm) for loc, lm in entries if lm and lm >= cutoff),
                    key=lambda e: e[1], reverse=True)[:MAX_PAGES_PER_SITE]
    items = []
    for loc, lastmod in recent:
        try:
            page = get(client, loc, settings=settings)
        except Exception as exc:  # noqa: BLE001 - one bad page must not drop the site
            log.warning("sitemap %s page %s failed: %s", site, loc, exc)
            continue
        it = parse_page(page.text, loc, site, lastmod)
        if it and it.posted_at and it.posted_at >= cutoff:   # an edited old post keeps its old date
            items.append(it)
    return items


def fetch_rss(settings: Settings) -> list[Item]:
    cutoff = utcnow() - MAX_AGE
    items: list[Item] = []
    failed = []
    with make_client() as client:
        feeds = [(site, url, "rss") for site, url in RSS_FEEDS] + [(site, url, "news") for site, url in NEWS_FEEDS + CREATOR_FEEDS]
        for site, url, source in feeds:
            try:
                resp = get(client, url, settings=settings, dump_name=f"{source}_{site}.xml")
                batch = parse(resp.content, site, source)
            except Exception as exc:  # one dead feed must not drop the others
                log.warning("RSS feed %s (%s) failed: %s", site, url, exc)
                failed.append(site)
                continue
            fresh = [it for it in batch if it.posted_at and it.posted_at >= cutoff]
            log.info("RSS %s: %d entries, %d from the last %dh", site, len(batch), len(fresh),
                     MAX_AGE.total_seconds() // 3600)
            items.extend(fresh)
        for site, url, prefix in SITEMAP_FEEDS:
            try:
                batch = _fetch_sitemap(client, settings, site, url, prefix, cutoff)
            except Exception as exc:
                log.warning("sitemap %s (%s) failed: %s", site, url, exc)
                failed.append(site)
                continue
            log.info("sitemap %s: %d posts from the last %dh", site, len(batch), MAX_AGE.total_seconds() // 3600)
            items.extend(batch)
    if failed and len(failed) == len(feeds) + len(SITEMAP_FEEDS):
        raise RuntimeError(f"every RSS feed failed: {failed}")
    return items
