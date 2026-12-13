"""Claim checks for breakout posts (spec section 5, "Breakout posts" step 4)."""
from __future__ import annotations

import html
import json
import logging
import re
from pathlib import Path

import httpx

from .budget import Budget
from .explain import SourceRow, fetch_primary_text, numbered
from .fetchers.base import USER_AGENT
from .models import Item
from .schemas import ClaimCheckOut, clean_claimcheck, parse_claimcheck, remap_ids
from .xai import parse_json, render

log = logging.getLogger(__name__)
PROMPT = Path(__file__).parent / "prompts" / "claimcheck.md"
PRIMARY_HOSTS = ("github.com", "arxiv.org", "huggingface.co", "doi.org", "openreview.net", "paperswithcode.com",
                 # laws, bills, rulings and security advisories: the record a policy or security claim rests on
                 "gov", "gov.uk", "europa.eu", "cve.org",
                 "msrc.microsoft.com", "support.apple.com", "chromereleases.googleblog.com", "kb.cert.org")
SKIP_HOSTS = ("x.com", "twitter.com", "t.co", "pic.x.com", "bsky.app", "news.ycombinator.com")
POST_SITE = {"x": "X", "bsky": "Bluesky", "hn": "Hacker News"}


def author_label(post: Item) -> str:
    return post.author if post.source == "hn" else f"@{post.author}"


def audience(post: Item) -> str:
    n = post.author_followers
    if n is None:
        return "audience unknown"
    return f"{n:,} karma" if post.source == "hn" else f"{n:,} followers"


def post_words(post: Item) -> str:
    """What the post says. HN stories: the title plus any text (the body starts with the link)."""
    if post.source == "hn":
        return "\n".join(x for x in [post.title, post.body] if x)
    return post.body or post.title or ""


def engagement_text(post: Item) -> str:
    if post.source == "hn":
        return f"{post.score or 0:,} points · {post.comments or 0:,} comments"
    return f"{post.likes or 0:,} likes"
_URL = re.compile(r"https?://[^\s)>\]]+")


MAX_PDF_BYTES = 15_000_000


def pdf_text(data: bytes) -> tuple[str | None, str]:
    """Title and text of the first pages of a PDF (a bill, a report, a paper), best effort."""
    try:
        from io import BytesIO

        from pypdf import PdfReader
        reader = PdfReader(BytesIO(data))
        text = " ".join((p.extract_text() or "") for p in reader.pages[:5])
        title = reader.metadata.title if reader.metadata else None    # resolves indirect objects
    except Exception as e:  # noqa: BLE001  - a broken PDF is just an unreadable source
        log.info("pdf unreadable: %s", e)
        return None, ""
    return (str(title).strip() or None) if title else None, re.sub(r"\s+", " ", text).strip()[:4000]


def page_text(url: str, client: httpx.Client) -> tuple[str | None, str]:
    """Title and readable text of a web page or PDF (best effort)."""
    try:
        r = client.get(url)
        ctype = r.headers.get("content-type", "")
        if len(r.content) > MAX_PDF_BYTES:
            return None, ""
        if r.status_code == 200 and ("pdf" in ctype or r.content[:5] == b"%PDF-"):
            return pdf_text(r.content)
        if r.status_code != 200 or "html" not in ctype:
            return None, ""
        doc = r.text
    except httpx.HTTPError:
        return None, ""
    title = re.search(r"<title[^>]*>(.*?)</title>", doc, re.S | re.I)
    doc = re.sub(r"<(script|style|nav|footer|header)[^>]*>.*?</\1>", " ", doc, flags=re.S | re.I)
    text = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", doc))).strip()
    return (html.unescape(title.group(1).strip()) if title else None), text[:4000]


def build_sources(post: Item, client: httpx.Client, github_token: str = "") -> list[SourceRow]:
    site = POST_SITE.get(post.source, post.source)
    rows = [SourceRow("post", (post.title or "")[:200], site, author_label(post), post.url, post.posted_at,
                      engagement_text(post), text=post_words(post))]
    seen = set()
    for url in _URL.findall(post.body or ""):
        url = url.rstrip(".,;")
        host = re.sub(r"^www\.", "", httpx.URL(url).host or "")
        if not host or any(host == h or host.endswith("." + h) for h in SKIP_HOSTS) or url in seen:
            continue
        seen.add(url)
        # An HN story's own link is the thing its title makes claims about, so it is primary evidence.
        primary = any(host == h or host.endswith("." + h) for h in PRIMARY_HOSTS) or (post.source == "hn" and len(seen) == 1)
        row = SourceRow("primary" if primary else "discussion", None, host, None, url, None, None)
        if primary:
            row.text = fetch_primary_text(row, client, github_token)
            if not row.text:            # an article or PDF, not a repo/paper the API reads
                row.title, row.text = page_text(url, client)
        else:
            row.title, row.text = page_text(url, client)
        row.title = row.title or url
        if row.text:
            rows.append(row)
        if len(rows) >= 5:
            break
    return rows


def asks_a_question(post: Item) -> bool:
    """An Ask HN post with no link makes no claim to check (the web shows it as a "Question")."""
    return (post.source == "hn" and bool(re.match(r"ask hn\b", (post.title or "").strip(), re.I))
            and not re.search(r"https?://", post.body or ""))


def check(xai, budget: Budget, post: Item, sources: list[SourceRow]) -> ClaimCheckOut:
    """Run the LLM claim check. Without a primary source or without budget, the verdict is unverified.
    A question makes no claim, so it costs no call."""
    has_primary = any(s.kind == "primary" for s in sources)
    if asks_a_question(post) or not xai or not xai.enabled or not budget.can_spend(0.02):
        return ClaimCheckOut(verdict="unverified")
    prompt = render(PROMPT.read_text(), handle=author_label(post), audience=audience(post),
                    site=POST_SITE.get(post.source, post.source),
                    text=post_words(post)[:1000], sources=numbered(sources))
    out = None
    for attempt in (1, 2):
        res = xai.respond(prompt if attempt == 1 else prompt + "\n\nReply with JSON only.", max_output_tokens=1500)
        budget.record(f"claimcheck:{post.external_id}", res.cost_usd)
        try:
            out = parse_claimcheck(parse_json(res.text))
            break
        except (ValueError, TypeError):
            continue
    if out is None:
        return ClaimCheckOut(verdict="unverified")
    if not has_primary:
        out.claim_rows, out.verdict = [], "unverified"
    return out


def finalize(out: ClaimCheckOut, sources: list[SourceRow]) -> ClaimCheckOut:
    pos_to_id = {i: s.id for i, s in enumerate(sources, 1)}
    for r in out.claim_rows:
        r.source_ids = remap_ids(r.source_ids, pos_to_id)
    if out.context:
        out.context.source_ids = remap_ids(out.context.source_ids, pos_to_id)
    out.claim_summary_source_ids = remap_ids(out.claim_summary_source_ids, pos_to_id)
    return clean_claimcheck(out, {s.id for s in sources}, sources[0].id)


def context_json(out: ClaimCheckOut) -> str | None:
    return json.dumps(out.context.model_dump()) if out.context else None


def http_client() -> httpx.Client:
    return httpx.Client(timeout=20, follow_redirects=True, headers={"User-Agent": USER_AGENT})
