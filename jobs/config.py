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
# Official company blogs and newsrooms (jobs/fetchers/rss.py): (site name, feed URL).
# A post on its own is one source; it shows once HN, GitHub, HF or another feed covers the same story.
RSS_FEEDS = [
    ("OpenAI", "https://openai.com/news/rss.xml"),
    ("Google DeepMind", "https://deepmind.google/blog/rss.xml"),
    ("Google AI", "https://blog.google/technology/ai/rss/"),
    ("Hugging Face", "https://huggingface.co/blog/feed.xml"),
    ("Mistral AI", "https://mistral.ai/news/rss"),
    ("Meta", "https://about.fb.com/feed/"),
    ("Microsoft", "https://news.microsoft.com/source/feed/"),
    ("Apple Newsroom", "https://www.apple.com/newsroom/rss-feed.rss"),
    ("Apple ML Research", "https://machinelearning.apple.com/rss.xml"),
    ("NVIDIA", "https://blogs.nvidia.com/feed/"),
    ("NVIDIA Developer", "https://developer.nvidia.com/blog/feed"),
    ("AWS Machine Learning", "https://aws.amazon.com/blogs/machine-learning/feed/"),
    ("AWS News", "https://aws.amazon.com/blogs/aws/feed/"),
    ("GitHub", "https://github.blog/feed/"),
    ("GitHub Changelog", "https://github.blog/changelog/feed/"),
    ("Google Developers", "https://developers.googleblog.com/rss/"),
    ("Cloudflare", "https://blog.cloudflare.com/rss/"),
    ("Google", "https://blog.google/rss/"),
    ("AWS What's New", "https://aws.amazon.com/about-aws/whats-new/recent/feed/"),
    ("Mozilla", "https://blog.mozilla.org/en/feed/"),
]
# Tech press and aggregators: stored as source "news", a source of their own, so a story covered by
# the press and by a company's own post counts as two sources. Never primary evidence for a verdict.
NEWS_FEEDS = [
    ("TechCrunch", "https://techcrunch.com/feed/"),
    ("The Verge", "https://www.theverge.com/rss/index.xml"),
    ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/index"),
    ("Techmeme", "https://www.techmeme.com/feed.xml"),
    ("Lobsters", "https://lobste.rs/rss"),
    ("The Register", "https://www.theregister.com/headlines.atom"),
    ("Wired", "https://www.wired.com/feed/rss"),
    ("CNBC Tech", "https://www.cnbc.com/id/19854910/device/rss/rss.html"),
    ("Bloomberg Tech", "https://feeds.bloomberg.com/technology/news.rss"),
    ("404 Media", "https://www.404media.co/rss/"),
]
# Big tech creators' own blogs and newsletters (free; the same people jobs/creators.py follows on X).
# Stored as "news" so they show under Best discussions, but they count as the "social" source family
# with X posts (jobs/score.py): a creator writing about their own project never makes a topic visible alone.
CREATOR_FEEDS = [
    ("Simon Willison", "https://simonwillison.net/atom/everything/"),
    ("Latent Space", "https://www.latent.space/feed"),
    ("Interconnects", "https://www.interconnects.ai/feed"),
    ("Import AI", "https://importai.substack.com/feed"),
    ("One Useful Thing", "https://www.oneusefulthing.org/feed"),
    ("Ahead of AI", "https://magazine.sebastianraschka.com/feed"),
    ("Platformer", "https://www.platformer.news/rss/"),
    ("Stratechery", "https://stratechery.com/feed/"),
    ("Big Technology", "https://www.bigtechnology.com/feed"),
    ("Marcus on AI", "https://garymarcus.substack.com/feed"),
]
# Companies with no feed: read new pages from their sitemap. (site name, sitemap URL, news path prefix)
SITEMAP_FEEDS = [
    ("Anthropic", "https://www.anthropic.com/sitemap.xml", "https://www.anthropic.com/news/"),
    ("xAI", "https://x.ai/sitemap.xml", "https://spacexsi.com/news/"),   # x.ai now serves spacexsi.com
]
