"""Runtime settings, read from the environment. No secrets live in code."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


@dataclass(frozen=True)
class Settings:
    db_url: str = field(default_factory=lambda: _env("SUPABASE_DB_URL"))
    github_token: str = field(default_factory=lambda: _env("GITHUB_TOKEN"))
    reddit_client_id: str = field(default_factory=lambda: _env("REDDIT_CLIENT_ID"))
    reddit_client_secret: str = field(default_factory=lambda: _env("REDDIT_CLIENT_SECRET"))
    reddit_user_agent: str = field(
        default_factory=lambda: _env("REDDIT_USER_AGENT", "trend-radar/0.1")
    )
    # Directory to save raw API responses (used to refresh test fixtures).
    raw_dump_dir: str = field(default_factory=lambda: _env("RAW_DUMP_DIR"))

    # Clustering: cosine similarity needed to join a topic. 0.70 was the lowest value
    # without false merges in a sweep over one day of live data (scripts/tune_cluster.py).
    cluster_threshold: float = field(
        default_factory=lambda: float(_env("CLUSTER_THRESHOLD", "0.70"))
    )
    # How far back the pipeline looks when clustering and scoring.
    window_days: int = 8


SUBREDDITS = ["MachineLearning", "LocalLLaMA", "singularity"]
ARXIV_CATEGORIES = ["cs.AI", "cs.LG", "cs.CL", "cs.CV"]
HN_MIN_POINTS = 10
GITHUB_MIN_STARS = 40
# Lab blogs and newsletters (jobs/fetchers/rss.py): (site name, feed URL).
RSS_FEEDS = [
    ("OpenAI", "https://openai.com/news/rss.xml"),
    ("Google DeepMind", "https://deepmind.google/blog/rss.xml"),
    ("Google AI", "https://blog.google/technology/ai/rss/"),
    ("Hugging Face", "https://huggingface.co/blog/feed.xml"),
    ("Simon Willison", "https://simonwillison.net/atom/everything/"),
]
