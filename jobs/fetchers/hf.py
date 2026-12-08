"""Hugging Face: trending models and the daily papers feed."""
from __future__ import annotations

import logging
from datetime import timedelta

from ..config import Settings
from ..models import Item
from .base import get, make_client, parse_ts, utcnow

log = logging.getLogger(__name__)
MODELS = "https://huggingface.co/api/models"
PAPERS = "https://huggingface.co/api/daily_papers"


def parse_models(payload: list) -> list[Item]:
    items = []
    for m in payload:
        model_id = m.get("id") or m.get("modelId")
        if not model_id:
            continue
        tags = [t for t in (m.get("tags") or []) if ":" not in t][:12]
        body_parts = [m.get("pipeline_tag") or "", ", ".join(tags)]
        items.append(
            Item(
                source="hf",
                external_id=f"model:{model_id}",
                url=f"https://huggingface.co/{model_id}",
                title=model_id,
                body="\n".join(p for p in body_parts if p) or None,
                author=model_id.split("/")[0] if "/" in model_id else None,
                likes=m.get("likes") or 0,
                score=int(m.get("trendingScore") or 0),
                views=m.get("downloads") or 0,
                posted_at=parse_ts(m.get("createdAt")),
            )
        )
    return items


def parse_papers(payload: list) -> list[Item]:
    items = []
    for entry in payload:
        paper = entry.get("paper") or {}
        arxiv_id = paper.get("id")
        if not arxiv_id:
            continue
        summary = paper.get("ai_summary") or paper.get("summary") or entry.get("summary") or ""
        links = {paper.get("githubRepo"), paper.get("projectPage")} - {None, ""}
        body = "\n".join(sorted(links) + [summary]).strip()
        authors = paper.get("authors") or []
        items.append(
            Item(
                source="hf",
                external_id=f"paper:{arxiv_id}",
                url=f"https://huggingface.co/papers/{arxiv_id}",
                title=paper.get("title") or entry.get("title"),
                body=body or None,
                author=(authors[0].get("name") if authors else None),
                likes=paper.get("upvotes") or 0,
                comments=entry.get("numComments") or 0,
                stars=paper.get("githubStars"),
                # When it hit the daily papers list, not the arXiv date: that is the attention signal.
                posted_at=parse_ts(paper.get("submittedOnDailyAt") or entry.get("publishedAt")
                                   or paper.get("publishedAt")),
            )
        )
    return items


def fetch_hf(settings: Settings) -> list[Item]:
    items: list[Item] = []
    with make_client() as client:
        resp = get(
            client,
            MODELS,
            params={"sort": "trendingScore", "direction": -1, "limit": 100},
            settings=settings,
            dump_name="hf_models.json",
        )
        items.extend(parse_models(resp.json()))
        today = utcnow().date()
        for offset in (0, 1, 2):
            day = (today - timedelta(days=offset)).isoformat()
            try:
                resp = get(client, PAPERS, params={"date": day, "limit": 100},
                           settings=settings, dump_name=f"hf_papers_{day}.json")
            except Exception as exc:  # weekends / not yet published days 404
                log.info("No HF daily papers for %s (%s)", day, exc)
                continue
            items.extend(parse_papers(resp.json()))
    return items
