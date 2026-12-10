"""Dump cited claims and the text of the sources they cite, for the launch hand-check.

    python scripts/audit_citations.py --explainers 20 --breakouts 10 --out audit.json

Reads the live DB (SUPABASE_DB_URL), fetches every cited URL once, and writes one JSON file:
each claim with its text, the ids it cites, and per source the URL, HTTP status and a text excerpt.
A person (or Claude) then judges whether each source supports its claim. Nothing is written to the DB.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

import httpx
import psycopg

EXCERPT = 6000
UA = "trend-radar-audit/0.1 (+https://github.com/kanjali17/trend-radar)"


def page_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r'(?s)\sdata-[\w-]+="[^"]*"', " ", raw)   # HF pages embed big JSON blobs in data-props
    title = re.search(r"(?is)<title[^>]*>(.*?)</title>", raw)
    meta = re.search(r'(?is)<meta[^>]+name="description"[^>]+content="([^"]*)"', raw)
    body = re.sub(r"(?s)<[^>]+>", " ", raw)
    text = " ".join(p for p in [title and title.group(1), meta and meta.group(1), body] if p)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()[:EXCERPT]


HN_ITEM = re.compile(r"^https?://news\.ycombinator\.com/item\?id=(\d+)")


def fetch_hn(item_id: str) -> dict:
    """HN rate-limits its HTML pages; the official Firebase API is the supported way to read an item."""
    r = httpx.get(f"https://hacker-news.firebaseio.com/v0/item/{item_id}.json", timeout=20)
    it = r.json() or {}
    text = " ".join(p for p in [it.get("title"), it.get("url"), page_text(it.get("text") or "")] if p)
    return {"status": r.status_code, "final_url": f"https://news.ycombinator.com/item?id={item_id}",
            "excerpt": f"[HN {it.get('type')} by {it.get('by')}] {text}"[:EXCERPT]}


def fetch(url: str) -> dict:
    try:
        if m := HN_ITEM.match(url):
            return fetch_hn(m.group(1))
        r = httpx.get(url, follow_redirects=True, timeout=20, headers={"User-Agent": UA})
        ctype = r.headers.get("content-type", "")
        text = page_text(r.text) if "html" in ctype or "xml" in ctype or "text" in ctype else f"[{ctype}]"
        return {"status": r.status_code, "final_url": str(r.url), "excerpt": text}
    except Exception as exc:  # network trouble is a finding, not a crash
        return {"status": None, "final_url": None, "excerpt": f"[fetch failed: {exc}]"}


def explainer_claims(ex: dict) -> list[dict]:
    out = []
    for f in ("summary", "eli5"):
        for i, s in enumerate(ex[f] or []):
            out.append({"field": f"{f}[{i}]", "text": s.get("text"), "source_ids": s.get("source_ids") or []})
    for i, r in enumerate(ex["legit_rows"] or []):
        out.append({"field": f"legit_rows[{i}]", "text": f"Claim: {r.get('claim')} | Finding: {r.get('finding')}",
                    "source_ids": r.get("source_ids") or []})
    for i, t in enumerate(ex["takes"] or []):
        out.append({"field": f"takes[{i}]", "text": f"{t.get('author')}: {t.get('text')}", "source_ids": [t.get("source_id")]})
    if ex["affects"]:
        out.append({"field": "affects", "text": ex["affects"], "source_ids": ex["affects_source_ids"] or []})
    if ex["action_reason"]:
        out.append({"field": "action_reason", "text": ex["action_reason"], "source_ids": ex["action_source_ids"] or []})
    return [c for c in out if c["text"]]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--explainers", type=int, default=20)
    ap.add_argument("--breakouts", type=int, default=10)
    ap.add_argument("--out", default="audit.json")
    a = ap.parse_args()
    dsn = os.environ.get("SUPABASE_DB_URL")
    if not dsn:
        print("SUPABASE_DB_URL is not set", file=sys.stderr)
        return 1
    with psycopg.connect(dsn, options="-c default_transaction_read_only=on") as conn, conn.cursor() as cur:
        cur.execute(
            "select t.id, t.slug, t.name, e.summary, e.eli5, e.legit_rows, e.takes, e.affects, e.affects_source_ids, "
            "e.action_reason, e.action_source_ids, e.legit_verdict from explainers e join topics t on t.id = e.topic_id "
            "where t.source_count >= 2 and not t.hidden order by t.heat_score desc nulls last limit %s", (a.explainers,))
        cols = [d.name for d in cur.description]
        explainers = [dict(zip(cols, r)) for r in cur.fetchall()]
        cur.execute(
            "select b.id, i.title, i.url, b.claim_summary, b.claim_summary_source_ids, b.verdict, b.claim_rows "
            "from breakouts b join items i on i.id = b.item_id where b.verdict is not null "
            "order by b.detected_at desc limit %s", (a.breakouts,))
        cols = [d.name for d in cur.description]
        breakouts = [dict(zip(cols, r)) for r in cur.fetchall()]
        sources: dict[int, dict] = {}
        tids = [e["id"] for e in explainers]
        bids = [b["id"] for b in breakouts]
        cur.execute("select id, topic_id, breakout_id, kind, title, site, url from sources "
                    "where topic_id = any(%s) or breakout_id = any(%s)", (tids, bids))
        for sid, tid, bid, kind, title, site, url in cur.fetchall():
            sources[sid] = {"id": sid, "topic_id": tid, "breakout_id": bid, "kind": kind, "title": title, "site": site, "url": url}

    items = []
    for e in explainers:
        items.append({"type": "explainer", "slug": e["slug"], "name": e["name"], "verdict": e["legit_verdict"],
                      "claims": explainer_claims(e)})
    for b in breakouts:
        claims = [{"field": f"claim_rows[{i}]", "text": f"Claim: {r.get('claim')} | Finding: {r.get('finding')}",
                   "source_ids": r.get("source_ids") or []} for i, r in enumerate(b["claim_rows"] or [])]
        if b["claim_summary"]:
            claims.append({"field": "claim_summary", "text": b["claim_summary"], "source_ids": b["claim_summary_source_ids"] or []})
        items.append({"type": "breakout", "id": b["id"], "name": b["title"], "post_url": b["url"],
                      "verdict": b["verdict"], "claims": claims})

    cited = {sid for it in items for c in it["claims"] for sid in c["source_ids"] if sid in sources}
    urls = sorted({sources[s]["url"] for s in cited})
    with ThreadPoolExecutor(4) as pool:
        fetched = dict(zip(urls, pool.map(fetch, urls)))
    for sid in cited:
        sources[sid].update(fetched[sources[sid]["url"]])
    for it in items:
        for c in it["claims"]:
            c["missing_ids"] = [s for s in c["source_ids"] if s not in sources]
    json.dump({"items": items, "sources": {s: sources[s] for s in cited}}, open(a.out, "w"), indent=1, default=str)
    ok = sum(1 for u in urls if (fetched[u]["status"] or 0) < 400 and fetched[u]["status"])
    print(f"{len(items)} items, {sum(len(i['claims']) for i in items)} claims, {len(urls)} urls, {ok} opened")
    return 0


if __name__ == "__main__":
    sys.exit(main())
