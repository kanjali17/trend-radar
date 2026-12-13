"""Plain data types shared by fetchers, clustering, scoring and stores."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import numpy as np

SOURCES = ("hn", "reddit", "github", "hf", "arxiv", "rss", "news", "x")
CATEGORIES = ("Models", "Tools", "Research", "Companies", "Drama")


@dataclass
class Item:
    source: str
    external_id: str
    url: str
    title: str | None = None
    body: str | None = None
    author: str | None = None
    author_followers: int | None = None
    likes: int | None = None
    reposts: int | None = None
    comments: int | None = None
    score: int | None = None
    stars: int | None = None
    views: int | None = None
    posted_at: datetime | None = None
    fetched_at: datetime | None = None
    embedding: np.ndarray | None = None
    id: int | None = None

    @property
    def key(self) -> tuple[str, str]:
        return (self.source, self.external_id)

    @property
    def kind(self) -> str:
        """Finer-grained source used for naming and categories (hf models vs papers)."""
        if self.source == "hf":
            return "hf_paper" if self.external_id.startswith("paper:") else "hf_model"
        return self.source

    def embed_text(self) -> str:
        return f"{self.title or ''}\n{(self.body or '')[:500]}".strip()


@dataclass
class Topic:
    slug: str
    name: str
    one_liner: str | None = None
    category: str | None = None
    first_seen: datetime | None = None
    heat_score: float = 0.0
    velocity: float = 0.0
    status: str | None = None
    source_count: int = 0
    interest_tags: list[str] = field(default_factory=list)
    centroid: np.ndarray | None = None
    updated_at: datetime | None = None
    id: int | None = None
    # LLM naming state (jobs/llm_naming.py). `hidden` topics are not AI/tech news for developers.
    llm_named: bool = False
    naming_tries: int = 0
    hidden: bool = False
    # Importance (jobs/rank.py): what the Radar ranks by.
    importance: float = 0.0
    must_know: bool = False
    # A tier-1 AI lab's own launch, security or policy post (importance.official_post). Sticky once set.
    official: bool = False

    @property
    def visible(self) -> bool:
        """Two independent sources, or a lab's own announcement (mirrors topics.visible in Postgres)."""
        return self.source_count >= 2 or self.official
