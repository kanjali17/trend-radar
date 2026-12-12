"""Rebuild Items from saved raw API responses (RAW_DUMP_DIR output or test fixtures)."""
from __future__ import annotations

import json
from pathlib import Path

from .fetchers import arxiv, github, hf, hn, reddit, rss
from .models import Item


def load_raw(directory: str | Path) -> list[Item]:
    d = Path(directory)
    items: list[Item] = []
    for path in sorted(d.iterdir()):
        name = path.name
        if name.startswith("hn_"):
            items += hn.parse(json.loads(path.read_text()))
        elif name.startswith("reddit_"):
            items += reddit.parse(json.loads(path.read_text()))
        elif name.startswith("github_"):
            items += github.parse(json.loads(path.read_text()))
        elif name == "hf_models.json":
            items += hf.parse_models(json.loads(path.read_text()))
        elif name.startswith("hf_papers_"):
            items += hf.parse_papers(json.loads(path.read_text()))
        elif name.startswith(("rss_", "news_")):
            source, site = path.stem.split("_", 1)
            items += rss.parse(path.read_bytes(), site, source)
        elif name.startswith("arxiv"):
            items += arxiv.parse(path.read_bytes())
    # The same paper can appear on two daily-paper days; keep the first.
    seen, unique = set(), []
    for it in items:
        if it.key not in seen:
            seen.add(it.key)
            unique.append(it)
    return unique
