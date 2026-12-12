"""Bug-regression properties: link keys, the RSS / sitemap reader and the HN tech filter.

Each test fails on the code just before the named fix and passes now.
"""
import importlib
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

from hypothesis import assume, example, given
from hypothesis import strategies as st

from jobs.tests.conftest import NOW, mk


def _m(name):
    return importlib.import_module(f"jobs.{name}")


HOST = st.from_regex(r"[a-z]{3,10}\.(com|org|io|net)", fullmatch=True).filter(
    lambda h: h not in ("github.com", "arxiv.org", "huggingface.co"))
SEG = st.from_regex(r"[a-z0-9]{1,8}", fullmatch=True)
PARAM = st.from_regex(r"[a-z]{1,6}", fullmatch=True).filter(
    lambda p: not _m("links")._TRACKING.match(p))
VALUE = st.from_regex(r"[A-Za-z0-9_-]{1,11}", fullmatch=True)


@given(HOST, st.lists(SEG, max_size=2).map("/".join), PARAM, VALUE, VALUE)
@example("youtube.com", "watch", "v", "dQw4w9WgXcQ", "aBcDeFgHiJk")
def test_page_naming_query_params_stay_in_url_keys(host, path, param, a, b):
    """24e407b: the query was dropped from URL keys, so youtube.com/watch?v=A and ?v=B (two
    unrelated stories) shared a key and merged into one topic."""
    assume(a != b)
    url = f"https://{host}/{path}".rstrip("/")
    ka, kb = (_m("links").url_key(f"{url}?{param}={v}") for v in (a, b))
    assert ka and kb and ka != kb


@given(st.datetimes(min_value=datetime(2000, 1, 1), max_value=datetime(2030, 1, 1))  # noqa: DTZ001 - naive on purpose
       .map(lambda d: d.replace(microsecond=0)), st.sampled_from(["-0000", ""]))
@example(datetime(2026, 12, 11, 9, 30), "-0000")
def test_zoneless_rss_dates_are_read_as_utc(when, zone):
    """24e407b: an RFC 822 date with "-0000" or no zone parsed as a naive datetime, which then
    crashed (or silently skipped) the "last 72 hours" comparison."""
    stamp = format_datetime(when).rsplit(" ", 1)[0] + (f" {zone}" if zone else "")
    xml = f"""<rss><channel><item><title>Post</title><link>https://lab.example/p</link>
<pubDate>{stamp}</pubDate></item></channel></rss>"""
    (it,) = _m("fetchers.rss").parse(xml, "Lab")
    assert it.posted_at.tzinfo is not None
    assert it.posted_at == when.replace(tzinfo=timezone.utc)


@given(HOST, st.lists(SEG, min_size=1, max_size=3).map("/".join), st.from_regex(r"[a-z]{3,10}", fullmatch=True))
@example("openai.com", "index/gpt-6-3", "simonwillison")
def test_link_blog_entry_shares_a_key_with_the_launch_post(host, path, blog):
    """3b5a8f3: a link-blog entry about a launch lost its href when the HTML was stripped, so it
    never met the HN story linking the same launch post and the launch stayed single-source.
    (A link back to the blog's own site is not a launch post: 000b5db skips those.)"""
    assume(host != f"{blog}.net")
    launch = f"https://{host}/{path}"
    xml = f"""<rss><channel><item><title>A new model</title><link>https://{blog}.net/2026/note</link>
<description>&lt;p&gt;Notes on &lt;a href="{launch}"&gt;the launch&lt;/a&gt;.&lt;/p&gt;</description>
</item></channel></rss>"""
    (entry,) = _m("fetchers.rss").parse(xml, blog)
    story = mk("hn", "777", "The new model is out", body=launch)
    links = _m("links")
    assert links.keys_for(entry) & links.keys_for(story)


SAFE_TEXT = st.text(alphabet=st.characters(blacklist_characters="<>&\r\n", codec="ascii",
                                           blacklist_categories=("Cc",)), min_size=1, max_size=60)


@given(SAFE_TEXT.filter(lambda s: '"' not in s), SAFE_TEXT.filter(lambda s: "'" not in s))
@example("Anthropic's new model", 'The "Fable" launch')
def test_meta_values_are_read_whole(title, desc):
    """138ef65: meta content was cut at the first quote of the other kind ("Anthropic's" became
    "Anthropic", 'The "Fable" launch' became "The ")."""
    title = " ".join(title.split())
    desc = " ".join(desc.split())
    assume(title and desc)
    page = f"""<meta property="og:title" content="{title}"/>\n<meta content='{desc}' name='description'/>"""
    it = _m("fetchers.rss").parse_page(page, "https://lab.example/p", "Zzqx", NOW)
    assert it is not None
    assert it.title == title
    assert it.body.split("\n")[0] == desc


@given(st.lists(st.from_regex(r"[A-Z][a-z]{1,8}", fullmatch=True), min_size=1, max_size=5).map(" ".join),
       st.sampled_from(["–", "—", "-", "|"]), st.sampled_from(["Anthropic", "xAI", "Microsoft"]))
@example("Claude Fable 5.2", "–", "Anthropic")
def test_site_suffix_is_dropped_from_page_titles(title, dash, site):
    """138ef65: page titles ending "– Anthropic" or "— xAI" (en/em dash) kept the site name."""
    it = _m("fetchers.rss").parse_page(f"<title>{title} {dash} {site}</title>", "u", site, NOW)
    assert it.title == title


@given(st.lists(SEG, min_size=1, max_size=4, unique=True), st.integers(1, 5))
@example(["fable-launch"], 1)
def test_sitemap_index_children_are_followed(slugs, n_children):
    """138ef65: xAI moved its news to a sitemap index, which lists other sitemaps instead of pages,
    so the reader found no posts at all."""
    rss = _m("fetchers.rss")
    lastmod = (NOW - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    ns = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
    children = [f"https://site.example/sitemap-{i}.xml" for i in range(min(n_children, len(slugs)))]
    pages = {c: [] for c in children}
    for i, s in enumerate(slugs):
        pages[children[i % len(children)]].append(f"https://site.example/news/{s}")
    docs = {"https://site.example/sitemap.xml":
            f"<sitemapindex {ns}>" + "".join(f"<sitemap><loc>{c}</loc></sitemap>" for c in children)
            + "</sitemapindex>"}
    for c, locs in pages.items():
        docs[c] = f"<urlset {ns}>" + "".join(f"<url><loc>{u}</loc><lastmod>{lastmod}</lastmod></url>"
                                             for u in locs) + "</urlset>"

    class Resp:
        def __init__(self, url):
            body = docs.get(url) or (f'<meta property="og:title" content="Post {url.rsplit("/", 1)[-1]}"/>'
                                     f'<meta property="article:published_time" content="{lastmod}"/>')
            self.content, self.text = body.encode(), body

    import pytest
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(rss, "get", lambda client, url, **kw: Resp(url))
        items = rss._fetch_sitemap(None, None, "Site", "https://site.example/sitemap.xml",
                                   "https://site.example/news/", NOW - timedelta(hours=72))
    assert {it.url for it in items} == {f"https://site.example/news/{s}" for s in slugs}


PLAIN_WORDS = ["replacing", "the", "in", "my", "house", "old", "champion", "retires", "seeding", "utah",
               "of", "coffee", "and", "sleep", "painting", "garden", "new", "kitchen", "storm", "rain"]


@given(st.lists(st.sampled_from(PLAIN_WORDS), max_size=4), st.lists(st.sampled_from(PLAIN_WORDS), max_size=4),
       st.sampled_from(["windows", "Windows", "cloud", "Cloud", "arm", "Arm", "Meta-analysis", "chrome",
                        "security", "breach", "exploit", "VC", "YC", "Intel", "Amazon", "Tesla"]))
@example(["replacing", "the"], ["in", "my", "house"], "windows")
def test_everyday_words_do_not_count_as_tech_news(before, after, word):
    """138ef65: the broader HN tech filter matched words with everyday meanings ("windows",
    "cloud", "arm", "meta-analysis"), so home-repair and weather stories reached the Radar."""
    title = " ".join(before + [word] + after)
    assert not _m("fetchers.hn").is_tech(title, "")
