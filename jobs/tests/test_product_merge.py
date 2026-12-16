"""One launch posted several times on a company's own blogs is one story (Lyria 4, Dec 15)."""
from datetime import timedelta

import pytest

from jobs import links
from jobs.store import MemoryStore
from jobs.tests.conftest import NOW, mk
from jobs.tests.test_pipeline import run

A = "https://blog.google/innovation-and-ai/models-and-research/google-deepmind/lyria-4/"
B = "https://blog.google/innovation-and-ai/models-and-research/google-labs/introducing-lyria-4/"


@pytest.mark.parametrize("url, title, key", [
    (A, "Lyria 4: Evolving music generation into co-production", "product:google:lyria-4"),
    ("https://deepmind.google/blog/lyria-4-evolving/", "Lyria 4: Evolving music generation", "product:google:lyria-4"),
    (B, "Introducing Lyria 4 in Google Flow Music", "product:google:lyria-4"),
    ("https://openai.com/index/introducing-gpt-6-3-astra/", "Introducing GPT-6.3 Astra", "product:openai:gpt-6.3-astra"),
    ("https://blog.google/products/gemini/x/", "Gemini 3.5 Pro is now available", "product:google:gemini-3.5-pro"),
    ("https://blog.google/products/gemini/f/", "Introducing Gemini 3.5 Flash", "product:google:gemini-3.5-flash"),
    ("https://blog.google/technology/gemma-3n/", "Introducing Gemma 3n", None),                   # not "Gemma 3"
    ("https://openai.com/index/gpt-4o/", "Introducing GPT-4o", None),
    ("https://blog.google/company-news/d/", "December 2025: updates", None),
    ("https://blog.google/company-news/q/", "Q3 2026: earnings", None),
    ("https://blog.google/products/gemini/y/", "Gemini 3 helps students study", None),           # about it, not its launch
    ("https://www.theverge.com/x/google-lyria-4", "Lyria 4 lays out a song's structure", None),  # coverage: no key
    ("https://openai.com/index/how-we-train/", "How we trained our models", None),
])
def test_product_key(url, title, key):
    assert links.product_key(mk("rss", url, title, url=url)) == key


def lyria(ext, url, title, hours_ago, body):
    return mk("rss", ext, title, body=body, url=url, hours_ago=hours_ago)


POST_A = ("a", A, "Lyria 4: Evolving music generation into co-production", 3,
          "DeepMind researchers describe structured planning, timestamped outlines and targeted edits")
POST_B = ("b", B, "Introducing Lyria 4 in Google Flow Music", 2,
          "Creators in Flow can now sketch tracks, swap stems and export to their DAW")


def test_new_posts_of_one_launch_form_one_topic(monkeypatch):
    store = MemoryStore()
    run(store, monkeypatch, [lyria(*POST_A), lyria(*POST_B)], NOW)
    assert len({t for t, _ in store.topic_items}) == 1


def test_existing_duplicate_topics_are_merged_into_the_oldest(monkeypatch):
    store = MemoryStore()
    monkeypatch.setattr(links, "product_key", lambda item: None)     # how they were split before the fix
    run(store, monkeypatch, [lyria(*POST_A)], NOW)
    run(store, monkeypatch, [lyria(*POST_B)], NOW + timedelta(minutes=10))
    assert len(store.topics) == 2
    monkeypatch.undo()
    run(store, monkeypatch, [lyria(*POST_A)], NOW + timedelta(minutes=20))   # the next run re-fetches a post
    keep, drop = sorted(store.topics)
    assert {t for t, _ in store.topic_items} == {keep}
    assert len(store.topic_items) == 2
    assert store.topics[drop].hidden and not store.topics[keep].hidden


def test_merged_away_topic_takes_no_new_items(monkeypatch):
    store = MemoryStore()
    monkeypatch.setattr(links, "product_key", lambda item: None)
    run(store, monkeypatch, [lyria(*POST_A)], NOW)
    run(store, monkeypatch, [lyria(*POST_B)], NOW + timedelta(minutes=10))
    monkeypatch.undo()
    run(store, monkeypatch, [lyria(*POST_A)], NOW + timedelta(minutes=20))
    keep, drop = sorted(store.topics)
    # Coverage worded like the merged-away post: it must join a visible topic, not the hidden one.
    run(store, monkeypatch, [mk("news", "v", "Introducing Lyria 4 in Google Flow Music",
                                body=POST_B[4], url="https://www.theverge.com/lyria-4", hours_ago=1)],
        NOW + timedelta(minutes=30))
    assert all(t != drop for t, _ in store.topic_items)
