"""A tier-1 AI lab's own launch, security or policy post shows before a second source picks it up
(DECISIONS.md, 2026-12-13). Everything else keeps the two-source rule."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from jobs import run_trends
from jobs.config import Settings
from jobs.embed import HashEmbedder
from jobs.importance import official_post
from jobs.models import Topic
from jobs.tests.conftest import NOW, mk

LAUNCH = mk("rss", "oai-1", "Introducing GPT-6.4", "Today we're launching GPT-6.4, our new model.",
            url="https://openai.com/index/introducing-gpt-6-4/", author="OpenAI")


def test_lab_launch_post_is_official():
    assert official_post([LAUNCH], "GPT-6.4", "OpenAI's new model")


@pytest.mark.parametrize("item", [
    # high-volume company feeds keep the two-source rule
    mk("rss", "aws-1", "Amazon Bedrock now supports a new model", url="https://aws.amazon.com/about-aws/whats-new/2026/12/x/"),
    mk("rss", "gh-1", "Copilot now available in more IDEs", url="https://github.blog/changelog/2026-12-12-x/"),
    mk("rss", "g-1", "Introducing new Pixel features", url="https://blog.google/products/pixel/x/"),
    # a lab's how-to or recap is not news that can't wait
    mk("rss", "oai-2", "How to use GPT-6 for spreadsheets", url="https://openai.com/index/how-to-x/"),
    mk("rss", "oai-3", "2026 in review", url="https://openai.com/index/2026-in-review/"),
    # coverage of a lab is not the lab's own post
    mk("news", "tc-1", "OpenAI launches GPT-6.4", url="https://techcrunch.com/2026/12/12/openai-gpt-6-4/"),
    mk("hn", "1", "Introducing GPT-6.4", url="https://news.ycombinator.com/item?id=1"),
])
def test_other_posts_are_not_official(item):
    assert not official_post([item], item.title, None)


def test_xai_news_channel_is_official():
    # x.ai now serves its news from spacexsi.com/news (config.SITEMAP_FEEDS)
    post = mk("rss", "xai-1", "Introducing Grok 5", "Today we're launching Grok 5.",
              url="https://spacexsi.com/news/grok-5", author="xAI")
    assert official_post([post], "Grok 5", "xAI's new model")


@pytest.mark.parametrize("url", [
    "https://about.fb.com/news/2026/12/introducing-llama-5/",   # Meta's newsroom is mostly product news
    "https://blog.google/technology/aiweekly/introducing-x/",  # prefix must end at a path boundary
    "https://spacexsi.com/careers/introducing-x/",
])
def test_lookalike_channels_are_not_official(url):
    post = mk("rss", "x-1", "Introducing Model X", "Today we're launching Model X.", url=url)
    assert not official_post([post], "Model X", "a new model")


def test_official_topic_is_visible_with_one_source():
    assert Topic(slug="a", name="a", source_count=1, official=True).visible
    assert not Topic(slug="b", name="b", source_count=1).visible


DSN = os.environ.get("TEST_DATABASE_URL")


@pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")
def test_lab_launch_shows_to_readers_on_one_source(monkeypatch):
    import psycopg

    from jobs.store import PostgresStore

    root = Path(__file__).resolve().parents[2]
    with psycopg.connect(DSN, autocommit=True) as conn:
        for role in ("anon", "authenticated"):
            conn.execute(f"do $$ begin create role {role} nologin; exception when duplicate_object then null; end $$")
    subprocess.run([sys.executable, str(root / "scripts" / "migrate.py")], check=True,
                   env={**os.environ, "SUPABASE_DB_URL": DSN})
    with psycopg.connect(DSN, autocommit=True) as conn:
        conn.execute("truncate items, topics, topic_items, snapshots, job_runs restart identity cascade")
    store = PostgresStore(DSN)
    other = mk("rss", "aws-9", "Amazon Bedrock now supports Zeta", url="https://aws.amazon.com/about-aws/whats-new/2026/12/zeta/")
    monkeypatch.setattr(run_trends, "fetch_all", lambda s, only=None: ([LAUNCH, other], {"replay": "ok"}))
    run_trends.run_once(store, Settings(cluster_threshold=0.99), HashEmbedder(), now=NOW)
    with psycopg.connect(DSN, autocommit=True) as conn:
        rows = conn.execute("select name, source_count, official, visible from topics order by id").fetchall()
        assert [(r[1], r[2], r[3]) for r in rows] == [(1, True, True), (1, False, False)]
        conn.execute("set role anon")
        seen = conn.execute("select count(*) from topics").fetchone()[0]
        conn.execute("reset role")
    assert seen == 1
    run_trends.run_once(store, Settings(cluster_threshold=0.99), HashEmbedder(), now=NOW)   # re-run: no duplicates
    with psycopg.connect(DSN, autocommit=True) as conn:
        assert conn.execute("select count(*), bool_and(official = visible) from topics").fetchone() == (2, True)
