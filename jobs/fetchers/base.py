"""HTTP helpers shared by fetchers: retries, a polite User-Agent, raw dumps."""
from __future__ import annotations

import json
import logging
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from ..config import Settings

log = logging.getLogger(__name__)
USER_AGENT = "trend-radar/0.1 (+https://github.com/kanjali17/trend-radar)"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def parse_ts(value) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc)
    s = str(value).replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def make_client(headers: dict | None = None) -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": USER_AGENT, **(headers or {})},
        timeout=httpx.Timeout(30.0),
        follow_redirects=True,
    )


def get(client: httpx.Client, url: str, *, params=None, settings: Settings | None = None,
        dump_name: str | None = None, retries: int = 3) -> httpx.Response:
    """GET with backoff on 429/5xx. Saves the body when RAW_DUMP_DIR is set."""
    delay = 2.0
    for attempt in range(retries):
        try:
            resp = client.get(url, params=params)
        except httpx.TransportError as exc:
            if attempt == retries - 1:
                raise
            log.warning("GET %s failed (%s), retrying", url, exc)
            time.sleep(delay)
            delay *= 2
            continue
        if resp.status_code in (429, 500, 502, 503, 504) and attempt < retries - 1:
            wait = float(resp.headers.get("retry-after") or delay)
            log.warning("GET %s -> %s, retrying in %.0fs", url, resp.status_code, wait)
            time.sleep(min(wait, 60))
            delay *= 2
            continue
        resp.raise_for_status()
        if settings and settings.raw_dump_dir and dump_name:
            out = Path(settings.raw_dump_dir)
            out.mkdir(parents=True, exist_ok=True)
            safe = re.sub(r"[^\w.-]", "_", dump_name)
            (out / safe).write_bytes(resp.content)
        return resp
    raise RuntimeError("unreachable")


def dump_json(obj) -> str:
    return json.dumps(obj, default=str)


def strip_html(text: str) -> str:
    """HN comment HTML → plain text."""
    import html as _html

    text = re.sub(r"<p>", "\n\n", text or "")
    text = re.sub(r"<[^>]+>", "", text)
    return _html.unescape(text).strip()
