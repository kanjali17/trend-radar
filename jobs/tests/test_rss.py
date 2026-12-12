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
    monkeypatch.setattr(rss, "NEWS_FEEDS", [])
    monkeypatch.setattr(rss, "CREATOR_FEEDS", [])
    monkeypatch.setattr(rss, "SITEMAP_FEEDS", [])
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


PAGE = """<html><head><title>Introducing Claude Fable 5.2 \\ Anthropic</title>
<meta property="og:title" content="Introducing Claude Fable 5.2"/>
<meta content="Our most capable model yet." property="og:description"/>
<meta property="article:published_time" content="2026-12-11T08:30:00Z"/></head></html>"""


def test_sitemap_lists_news_pages_only():
    entries = rss.parse_sitemap((FIX / "sitemap_Anthropic.xml").read_bytes(), "https://www.anthropic.com/news/")
    assert [u for u, _ in entries] == ["https://www.anthropic.com/news/claude-fable-5-2",
                                       "https://www.anthropic.com/news/old-post"]


def test_page_meta_tags_make_an_item():
    it = rss.parse_page(PAGE, "https://www.anthropic.com/news/claude-fable-5-2", "Anthropic", None)
    assert (it.title, it.body, it.author) == ("Introducing Claude Fable 5.2", "Our most capable model yet.", "Anthropic")
    assert it.posted_at.isoformat() == "2026-12-11T08:30:00+00:00"
    bare = rss.parse_page("<title>Claude Fable 5.2 | Anthropic</title>", "u", "Anthropic", NOW)
    assert bare.title == "Claude Fable 5.2" and bare.posted_at == NOW


def test_sitemap_fetch_reads_only_recent_pages(monkeypatch):
    monkeypatch.setattr(rss, "RSS_FEEDS", [])
    monkeypatch.setattr(rss, "NEWS_FEEDS", [])
    monkeypatch.setattr(rss, "CREATOR_FEEDS", [])
    monkeypatch.setattr(rss, "SITEMAP_FEEDS", [("Anthropic", "map", "https://www.anthropic.com/news/")])
    monkeypatch.setattr(rss, "utcnow", lambda: NOW + timedelta(days=3))       # Dec 11 18:00
    fetched = []

    class Resp:
        def __init__(self, body):
            self.content, self.text = body.encode(), body

    def fake_get(client, url, **kw):
        fetched.append(url)
        return Resp((FIX / "sitemap_Anthropic.xml").read_text() if url == "map" else PAGE)

    monkeypatch.setattr(rss, "get", fake_get)
    items = rss.fetch_rss(Settings())
    assert fetched == ["map", "https://www.anthropic.com/news/claude-fable-5-2"]   # old post never fetched
    assert [i.title for i in items] == ["Introducing Claude Fable 5.2"]


def test_meta_values_keep_apostrophes_and_inner_quotes():
    page = """<meta property="og:title" content="Anthropic's new model"/>
<meta content='The "Fable" launch' name='description'/>"""
    it = rss.parse_page(page, "u", "Anthropic", NOW)
    assert (it.title, it.body) == ("Anthropic's new model", 'The "Fable" launch')
    assert rss.parse_page("<title>Claude Fable 5.2 – Anthropic</title>", "u", "Anthropic", NOW).title == "Claude Fable 5.2"


def test_sitemap_index_lists_children():
    index = b"""<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<sitemap><loc>https://x.example/sitemap-news.xml</loc></sitemap></sitemapindex>"""
    assert rss.child_sitemaps(index) == ["https://x.example/sitemap-news.xml"]
    assert rss.parse_sitemap(index, "https://x.example/news/") == []


def test_press_is_its_own_source_and_never_evidence(monkeypatch):
    """A launch post plus press coverage is two sources; the press article is discussion, not proof."""
    from jobs.explain import build_sources

    post = rss.parse((FIX / "rss_OpenAI.xml").read_bytes(), "OpenAI")[0]
    [press] = rss.parse((FIX / "rss_Simon_Willison.xml").read_bytes(), "TechCrunch", "news")
    assert (press.source, press.author) == ("news", "TechCrunch")
    assert keys_for(press) & keys_for(post)          # the article links the launch post
    store = MemoryStore()
    monkeypatch.setattr(run_trends, "fetch_all", lambda s, only=None: ([post, press], {"fake": "ok"}))
    run_trends.run_once(store, Settings(cluster_threshold=0.99), HashEmbedder(), now=NOW + timedelta(days=3))
    [topic] = [t for t in store.topics.values() if t.visible]
    assert topic.source_count == 2
    rows = {r.url: r for r in build_sources([post, press])}
    assert rows[press.url].kind == "discussion" and rows[press.url].site == "TechCrunch"
    assert not rows[press.url].evidence and rows[post.url].evidence


def test_aggregator_entry_keys_the_article_it_points_at():
    xml = b"""<rss version="2.0"><channel><item><title>Discord drops Electron (The Verge)</title>
<link>https://www.techmeme.com/261212/p5#a261212p5</link>
<description>&lt;A HREF="https://www.techmeme.com/261212/p5#a261212p5"&gt;&lt;IMG SRC="x.jpg"&gt;&lt;/A&gt;
&lt;A HREF="https://www.theverge.com/news/1/discord-rust"&gt;Discord drops Electron&lt;/A&gt;</description>
<pubDate>Sat, 12 Dec 2026 06:00:00 -0500</pubDate></item></channel></rss>"""
    [item] = rss.parse(xml, "Techmeme", "news")
    assert "url:theverge.com/news/1/discord-rust" in keys_for(item)


def test_two_outlets_on_one_story_are_two_sources():
    """Jensen Huang's Congress testimony was covered by The Verge, CNBC and Wired but by no HN thread."""
    from jobs.score import source_families

    verge = mk("news", "v", "Jensen Huang had another bad day in Congress", url="https://www.theverge.com/news/9/huang")
    cnbc = mk("news", "c", "Jensen Huang testifies again", url="https://www.cnbc.com/2026/12/12/huang.html")
    cnbc2 = mk("news", "c2", "Lawmakers grill Huang", url="https://www.cnbc.com/2026/12/12/grill.html")
    assert source_families([verge, cnbc, cnbc2]) == 2
    # A Techmeme entry pointing at the Verge article is the Verge's reporting, not a new source,
    # even when its text has a bare link with trailing punctuation.
    tm = mk("news", "t", "Huang (The Verge)", url="https://www.techmeme.com/261212/p5",
            body="See https://theverge.com/news/9/huang.\nhttps://www.techmeme.com/261212/p5 https://www.theverge.com/news/9/huang")
    lob = mk("news", "l", "Huang", url="https://www.theverge.com/news/9/huang")  # Lobsters links the article
    assert source_families([verge, tm, lob]) == 1
    # A Techmeme entry linking only home pages stays Techmeme.
    tm_home = mk("news", "t2", "Huang", url="https://www.techmeme.com/261212/p6", body="https://www.theverge.com/")
    assert source_families([verge, tm_home]) == 2
    aws_ml = mk("rss", "a", "Claude Managed Agents for Amazon Bedrock", author="AWS Machine Learning")
    aws_new = mk("rss", "b", "Claude Managed Agents for Amazon Bedrock is in preview", author="AWS What's New")
    assert source_families([aws_ml, aws_new]) == 1        # one company's own posts are one source


def test_hn_threads_count_once_per_linked_site():
    """The TRACE Act was on five HN threads about articles from different sites and nowhere else."""
    from jobs.score import source_families

    def hn(i, title, body, points=120):
        it = mk("hn", i, title, body=body)
        it.score = points
        return it

    a = hn("1", "Notes on the TRACE Act", "https://blog.example.org/trace-act")
    b = hn("2", "U.S. House - Trace Act [pdf]", "https://www.congress.gov/bill/119/hr/9999.pdf")
    dup = hn("3", "TRACE Act notes", "https://blog.example.org/trace-act?ref=x")
    ask = hn("4", "Ask HN: TRACE Act?", "What do you think?")
    ask2 = hn("5", "Ask HN: open weights", None)
    repost = hn("6", "Trace Act", "https://news.example.com/trace", points=3)
    assert source_families([a, b]) == 2
    assert source_families([a, dup]) == 1                  # the same site resubmitted is one source
    assert source_families([ask, ask2]) == 1               # text posts share one family
    assert source_families([a, ask]) == 2
    assert source_families([a, repost]) == 1               # a repost nobody engaged with adds nothing
    assert source_families([repost]) == 1                  # but still counts as HN on its own
