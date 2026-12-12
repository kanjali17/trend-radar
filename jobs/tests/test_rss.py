"""RSS/Atom lab-blog fetcher, and the URL key that ties a blog post to the HN story about it."""
from datetime import timedelta
from pathlib import Path

from jobs import run_trends
from jobs.config import Settings
from jobs.embed import HashEmbedder
from jobs.fetchers import rss
from jobs.links import keys_for, url_key
from jobs.store import MemoryStore
from jobs.tests.conftest import NOW, mk

FIX = Path(__file__).parent / "fixtures"


def test_parses_rss2_and_normalizes_hyphens():
    items = rss.parse((FIX / "rss_OpenAI.xml").read_bytes(), "OpenAI")
    assert [i.title for i in items] == ["Introducing GPT-6.3 Astra",
                                        "How Mozilla used GPT-6 Cyber to find 146 Firefox bugs"]
    first = items[0]
    assert first.source == "rss" and first.author == "OpenAI"
    assert first.url == first.external_id == "https://openai.com/index/introducing-gpt-6-3-astra"
    assert first.posted_at.isoformat() == "2026-12-11T19:00:00+00:00"
    assert first.body.startswith("We’re introducing GPT-6.3 Astra")


def test_parses_atom_and_strips_html():
    [item] = rss.parse((FIX / "rss_Simon_Willison.xml").read_bytes(), "Simon Willison")
    assert item.url == "https://simonwillison.net/2026/Dec/11/gpt-6-3-astra/"
    assert item.author == "Simon Willison"
    assert item.body == "OpenAI released GPT-6.3 Astra today.\nhttps://openai.com/index/introducing-gpt-6-3-astra/"
    assert item.posted_at.isoformat() == "2026-12-11T21:40:00+00:00"


def test_url_key_ignores_scheme_www_tracking_slash_and_home_pages():
    k = "url:openai.com/index/introducing-gpt-6-3-astra"
    assert url_key("https://openai.com/index/introducing-gpt-6-3-astra/") == k
    assert url_key("http://www.openai.com/index/introducing-gpt-6-3-astra?utm_source=x#top") == k
    assert url_key("https://openai.com/") is None
    assert url_key("https://github.com/acme/x") is None      # gh: key already covers repos
    assert url_key("https://huggingface.co/acme/model-7b") is None
    assert url_key("https://huggingface.co/blog/gemma-5") == "url:huggingface.co/blog/gemma-5"


def test_url_key_keeps_query_params_that_name_the_page():
    a = url_key("https://www.youtube.com/watch?v=AAA&utm_source=hn")
    b = url_key("https://youtube.com/watch?v=BBB")
    assert a == "url:youtube.com/watch?v=AAA" and a != b
    assert url_key("https://example.com/item.php?id=7&ref=x") == "url:example.com/item.php?id=7"


def test_rfc822_dates_without_a_zone_are_utc():
    assert rss._date("Fri, 11 Dec 2026 19:00:00 -0000").isoformat() == "2026-12-11T19:00:00+00:00"


def test_blog_post_and_hn_story_share_a_key():
    post = rss.parse((FIX / "rss_OpenAI.xml").read_bytes(), "OpenAI")[0]
    story = mk("hn", "50857431", "GPT-6.3 Astra",
               body="https://openai.com/index/introducing-gpt-6-3-astra/\n")
    assert keys_for(post) & keys_for(story) == {"url:openai.com/index/introducing-gpt-6-3-astra"}


def test_link_blog_entry_joins_the_launch_it_links_to():
    [entry] = rss.parse((FIX / "rss_Simon_Willison.xml").read_bytes(), "Simon Willison")
    post = rss.parse((FIX / "rss_OpenAI.xml").read_bytes(), "OpenAI")[0]
    assert keys_for(entry) == {"url:simonwillison.net/2026/Dec/11/gpt-6-3-astra",
                               "url:openai.com/index/introducing-gpt-6-3-astra"}
    assert keys_for(entry) & keys_for(post)


def test_fetch_skips_dead_feeds_and_old_posts(monkeypatch):
    monkeypatch.setattr(rss, "RSS_FEEDS", [("OpenAI", "ok"), ("Dead", "dead")])
    monkeypatch.setattr(rss, "utcnow", lambda: NOW + timedelta(days=5, hours=18))   # Dec 14 12:00

    class Resp:
        content = (FIX / "rss_OpenAI.xml").read_bytes()

    def fake_get(client, url, **kw):
        if url == "dead":
            raise RuntimeError("404")
        return Resp()

    monkeypatch.setattr(rss, "get", fake_get)
    items = rss.fetch_rss(Settings())
    assert [i.title for i in items] == ["Introducing GPT-6.3 Astra"]    # Mozilla post is > 72h old


def test_closed_model_launch_becomes_visible_with_its_blog_post(monkeypatch):
    """HN alone is one source, so the launch stays hidden until the lab's post joins it."""
    story = mk("hn", "50857431", "GPT-6.3 Astra", score=1318, comments=731,
               body="https://openai.com/index/introducing-gpt-6-3-astra/")
    other = mk("hn", "9", "A tiny Rust compiler for gardening robots", score=40)
    post = rss.parse((FIX / "rss_OpenAI.xml").read_bytes(), "OpenAI")[0]
    store = MemoryStore()

    def run(items, now):
        monkeypatch.setattr(run_trends, "fetch_all", lambda s, only=None: (items, {"fake": "ok"}))
        run_trends.run_once(store, Settings(cluster_threshold=0.99), HashEmbedder(), now=now)

    run([story, other], NOW)
    assert not any(t.visible for t in store.topics.values())
    run([story, other, post], NOW + timedelta(hours=3))
    [topic] = [t for t in store.topics.values() if t.visible]
    assert topic.name == "GPT-6.3 Astra" and topic.source_count == 2
