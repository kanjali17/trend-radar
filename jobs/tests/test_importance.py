"""Importance: realistic days, in the shapes production stores, checked by ordering.

Production shapes: HN and Reddit items keep their discussion URL, with the outbound link on the body's
first line; company blogs arrive as RSS items; X and Bluesky posts are never topic members (small
creators count through credible voices, `voice_weight`, from the Signal).

Scenarios from anjali's asks: big-company launches must top the feed (including companies whose
newsroom we don't read yet), drama involving major figures is real news, a small creator's breakout
must not vanish, and low-signal noise ranks below all of them.
"""
from datetime import datetime, timedelta, timezone

import pytest

from jobs import actors, importance
from jobs.models import Item

NOW = datetime(2026, 12, 12, 12, tzinfo=timezone.utc)
_n = iter(range(10_000))


def rss(url, title=""):
    return Item(source="rss", external_id=url, url=url, title=title, posted_at=NOW - timedelta(hours=7))


def hn(title, link=None, points=100, comments=50, age_h=6):
    i = next(_n)
    return Item(source="hn", external_id=str(i), url=f"https://news.ycombinator.com/item?id={i}", title=title,
                body=link, score=points, comments=comments, posted_at=NOW - timedelta(hours=age_h))


def reddit(title, link=None, points=500, comments=200, age_h=6):
    i = next(_n)
    return Item(source="reddit", external_id=str(i), url=f"https://reddit.com/r/x/comments/{i}", title=title,
                body=link, score=points, comments=comments, posted_at=NOW - timedelta(hours=age_h))


def gh(repo, stars=500):
    return Item(source="github", external_id=repo, url=f"https://github.com/{repo}", title=repo, stars=stars,
                fetched_at=NOW - timedelta(hours=3), posted_at=NOW - timedelta(days=30))


def arxiv(aid, title):
    return Item(source="arxiv", external_id=aid, url=f"https://arxiv.org/abs/{aid}", title=title,
                posted_at=NOW - timedelta(hours=20))


def imp(items, name, one_liner="", heat=60, first_seen_h=8, voices=0.0):
    return importance.compute(items, name, one_liner, heat, NOW - timedelta(hours=first_seen_h), NOW, voices)


GPT63 = imp([rss("https://openai.com/index/introducing-gpt-6-3-astra/", "Introducing GPT-6.3 Astra"),
             hn("GPT-6.3 Astra", "https://openai.com/index/introducing-gpt-6-3-astra/", 1300, 640)],
            "GPT-6.3 Astra", "OpenAI releases GPT-6.3 Astra with a 2M-token context window", heat=76)

# No Anthropic feed yet: the launch is seen through HN and Reddit links to anthropic.com.
ANTHROPIC = imp([hn("Claude Opus 5", "https://www.anthropic.com/news/claude-opus-5", 900, 420),
                 reddit("Anthropic just released Claude Opus 5", "https://www.anthropic.com/news/claude-opus-5", 3000, 800)],
                "Claude Opus 5", "Anthropic launches Claude Opus 5 with stronger coding", heat=55)

# Apple: only coverage links (no first-party URL at all), but broad and active.
APPLE = imp([hn("Apple announces M6 MacBook Pro", "https://www.theverge.com/apple-m6", 700, 500),
             reddit("Apple announces M6 MacBook Pro", "https://9to5mac.com/m6", 4000, 1500)],
            "Apple M6 MacBook Pro", "Apple announces the M6 MacBook Pro with a bigger neural engine", heat=60)

JENSEN = imp([hn("Jensen Huang under fire for remarks on AI jobs", "https://www.bloomberg.com/x", 800, 520),
              reddit("Nvidia CEO backlash", "https://www.cnbc.com/y", 4000, 900)],
             "Jensen Huang remarks backlash", "Nvidia's CEO faces criticism over comments about AI and jobs", heat=72)

# A small creator's result: on HN, and in the Signal through credible voices (no X item in the topic).
MATH = imp([hn("A counterexample to a recent sunflower bound", "https://arxiv.org/abs/2612.00002", 420, 180),
            arxiv("2612.00002", "A counterexample to the sunflower bound")],
           "Sunflower conjecture counterexample", "A small account's counterexample to a published bound", heat=58,
           voices=2.5)

PAPER = imp([arxiv("2612.00001", "Sparse attention at 10M tokens"), gh("somelab/sparse10m"),
             hn("Sparse attention at 10M tokens", "https://arxiv.org/abs/2612.00001", 200, 90)],
            "Sparse attention at 10M tokens", "A paper and code for linear-cost attention", heat=45)

SPAT = imp([hn("Indie founder's spat with a SaaS critic", "https://someblog.dev/spat", 150, 60),
            reddit("the founder drama continues", "https://someblog.dev/spat", 120, 40)],
           "Indie founder spat", "Two indie founders trade barbs over pricing", heat=64)

MEME = imp([hn("Show HN: I made an AI that rates sandwiches", "https://sandwich.ai", 120, 40),
            reddit("AI sandwich rater lol", "https://sandwich.ai", 300, 30)],
           "AI sandwich rater", "A joke app that rates sandwiches", heat=80)

DAY = {"gpt63": GPT63, "anthropic": ANTHROPIC, "apple": APPLE, "jensen": JENSEN, "math": MATH, "paper": PAPER,
       "spat": SPAT, "meme": MEME}


def test_big_company_launches_are_must_know():
    for key in ("gpt63", "anthropic", "apple"):
        value, parts = DAY[key]
        assert parts.must_know and value >= 75 and parts.event_type == "launch", key
    assert GPT63[1].first_party == "OpenAI" and ANTHROPIC[1].first_party == "Anthropic"
    assert APPLE[1].first_party is None and APPLE[1].about == "Apple"
    assert min(GPT63[0], ANTHROPIC[0]) > APPLE[0]          # their own announcement beats coverage only


def test_full_day_ordering():
    order = [k for k, _ in sorted(DAY.items(), key=lambda kv: -kv[1][0])]
    assert set(order[:3]) == {"gpt63", "anthropic", "apple"}
    assert order.index("jensen") < order.index("spat") and order.index("jensen") < order.index("meme")
    assert JENSEN[1].event_type == "drama" and JENSEN[1].about == "Nvidia"
    assert order.index("math") < order.index("meme") and order.index("math") < order.index("spat")
    assert order.index("paper") < order.index("meme")
    assert set(order[-2:]) == {"spat", "meme"}


def test_drama_ranks_well_only_with_a_major_actor():
    assert JENSEN[0] >= 50
    assert SPAT[0] < 40 and SPAT[1].about is None and SPAT[1].event_type == "drama"


def test_loud_is_not_enough():
    assert MEME[1].attention > GPT63[1].attention
    assert MEME[0] < PAPER[0] < GPT63[0]


def test_minor_blog_post_with_a_dead_repost_is_not_must_know():
    v, p = imp([rss("https://openai.com/index/openai-academy-india/", "Introducing OpenAI Academy India"),
                hn("OpenAI Academy India", "https://openai.com/index/openai-academy-india/", 3, 0)],
               "OpenAI Academy India", "OpenAI introduces an education program in India", heat=3)
    assert not p.must_know and v < 50


def test_company_repo_push_is_not_must_know():
    v, p = imp([gh("google/some-internal-lib", 40), hn("google/some-internal-lib", "https://github.com/google/some-internal-lib", 5, 1)],
               "some-internal-lib", "Google releases an internal library", heat=5)
    assert p.first_party == "Google" and not p.must_know and v < 50


def test_launch_on_an_old_topic_is_fresh_again():
    items = [rss("https://openai.com/index/new-codex/", "Introducing the new Codex"),
             hn("The new Codex", "https://openai.com/index/new-codex/", 900, 400)]
    for first_seen_h in (8, 80, 144):
        v, p = imp(items, "Codex", "OpenAI launches a new Codex agent", heat=80, first_seen_h=first_seen_h)
        assert p.must_know and v >= 80, first_seen_h


def test_freshness_by_event_type():
    old = [hn("Jensen Huang backlash", "https://x.example/a", 500, 500, age_h=72),
           reddit("Nvidia CEO backlash", "https://x.example/b", 500, 500, age_h=72)]
    new = [hn("Jensen Huang backlash", "https://x.example/a", 500, 500, age_h=2),
           reddit("Nvidia CEO backlash", "https://x.example/b", 500, 500, age_h=2)]
    stale, _ = imp(old, "Jensen Huang backlash", "Nvidia CEO faces backlash", heat=70, first_seen_h=72)
    fresh, _ = imp(new, "Jensen Huang backlash", "Nvidia CEO faces backlash", heat=70, first_seen_h=2)
    assert stale < fresh * 0.4
    assert importance.freshness("policy", 72) > importance.freshness("drama", 72)
    assert importance.freshness("drama", 10_000) == importance.FRESHNESS_FLOOR


def test_rumours_are_not_must_know():
    v, p = imp([hn("Rumor: OpenAI to launch X next week", "https://www.theinformation.com/x", 400, 300),
                reddit("OpenAI reportedly plans to launch X", "https://www.theinformation.com/x", 2000, 600)],
               "OpenAI X rumor", "Reports say OpenAI will launch X next week", heat=70)
    assert not p.must_know and p.first_party is None and p.about == "OpenAI"


@pytest.mark.parametrize("headline,kind", [
    ("Critical vulnerability in popular inference server (CVE-2026-1234)", "security"),
    ("OpenAI leaks API keys in public repo", "security"),
    ("FTC sues over AI pricing practices", "policy"),
    ("Bill Gates says AI will change work", "news"),
    ("Startup raises $2B to build chips", "funding"),
    ("Meta releases Llama 5", "launch"),
    ("OpenAI launches GPT-7 Fast at 2,000 tokens/sec", "launch"),
    ("Groq serves Llama 5 at 1,500 tok/sec", "news"),
    ("Show HN: My weekend hack for parsing PDFs", "news"),
    ("Exploiting sparsity for 3x faster inference", "news"),
    ("LLM-as-a-judge is unreliable, study finds", "research"),
    ("Meta releases Llama 5 with license that bans military use", "launch"),
    ("Google unveils Gemini 4, raises API prices", "launch"),
    ("Paper raises questions about SWE-bench", "research"),
    ("Reducing blast radius in Kubernetes", "news"),
    ("An Introduction to Diffusion Models", "news"),
    ("Proof of concept: running Llama on a toaster", "news"),
    ("Case study: migrating to Postgres", "news"),
    ("Nvidia CEO criticized for remarks", "drama"),
    ("Elon Musk feuds with Sam Altman", "drama"),
    ("Sam Altman fires back at Elon Musk", "drama"),
    ("Jensen Huang says coding is dead, developers push back", "drama"),
    ("Mira Murati exits OpenAI", "drama"),
    ("Ilya Sutskever joins Meta", "drama"),
    ("Microsoft lays off 6,000 employees", "drama"),
    ("Google kills Gemini Code Assist free tier", "product_change"),
    ("GPT-6.5 is out", "launch"),
    ("Qwen open-sources a 1T model", "launch"),
    ("Engineer fired after leaking roadmap", "drama"),
    ("Critics push back on OpenAI's new launch", "drama"),
])
def test_event_types(headline, kind):
    assert importance.event_type(headline, set()) == kind


def test_event_type_fallbacks_and_funding_size():
    assert importance.event_type("Sparse attention at scale", {"arxiv"}) == "research"
    assert importance.event_type("somelab/sparse10m", {"github"}) == "open_source"
    assert importance.event_weight("funding", "raises $2B") == 1.0
    # A company's own post saying it launched something stays a launch whatever else the headline says.
    assert importance.event_type("Pricing for our new model, now available", set(), first_party=True) == "launch"


def test_why_reads_in_plain_words():
    assert importance.why(GPT63[1]) == ["Official OpenAI news", "Launch", "2 independent sources"]
    assert importance.why(JENSEN[1])[:2] == ["Involves Nvidia", "Industry drama"]


@pytest.mark.parametrize("url,owner", [
    ("https://deepmind.google/discover/blog/x", "Google"),
    ("https://github.com/openai/codex", "OpenAI"),
    ("https://huggingface.co/meta-llama/Llama-5", "Meta"),
    ("https://huggingface.co/someone/model", None),
    ("https://huggingface.co/blog/smollm4", "Hugging Face"),
    ("https://huggingface.co/blog/someuser/my-post", None),
    ("https://x.com/AnthropicAI/status/1", "Anthropic"),
    ("https://x.com/sama/status/1", None),
    ("https://x.com/elonmusk/status/1", None),
    ("https://techcrunch.com/2026/openai-news", None),
    ("https://www.anthropic.com/news/claude-opus-5", "Anthropic"),
    ("https://chatgpt.com/share/abc", None),
    ("https://claude.ai/public/artifacts/abc", None),
    ("https://community.openai.com/t/bug/123", None),
    ("https://docs.google.com/document/d/abc", None),
    ("https://colab.research.google.com/drive/abc", None),
    ("https://play.google.com/store/apps/details?id=x", None),
    ("https://www.google.com/search?q=x", None),
    ("https://apps.apple.com/app/id1", None),
    ("https://www.apple.com/newsroom/2026/12/m6/", "Apple"),
    ("https://github.com/microsoft/vscode/issues/1", None),
    ("https://ai.google/discover/x", "Google"),
    ("https://www.llama.com/models/llama-5", "Meta"),
])
def test_owner_of_url(url, owner):
    a = actors.owner_of_url(url)
    assert (a.name if a else None) == owner


def test_first_party_prefers_announcements_over_repos():
    owner, announced = actors.first_party(["https://github.com/somelab/repo", "https://openai.com/index/x"])
    assert owner.name == "OpenAI" and announced
    owner, announced = actors.first_party(["https://github.com/google/lib"])
    assert owner.name == "Google" and not announced


@pytest.mark.parametrize("text,who", [
    ("Jensen Huang responds", "Nvidia"),
    ("a meta-analysis of apple pie recipes", None),
    ("Meta-learning for robot grasping", None),
    ("Cursor-based pagination in Postgres", None),
    ("Perplexity-based data filtering", None),
    ("Claude Shannon's information theory", None),
    ("Vera Rubin Observatory releases first images", None),
    ("The Gemini protocol turns 7", None),
    ("Threat Intel Feeds for small teams", None),
    ("Deforestation in the Amazon rainforest", None),
    ("Nikola Tesla's lost notes", None),
    ("Codex Seraphinianus, decoded", None),
    ("Grok the internals of the JVM", None),
    ("Claude Code gets plugins", "Anthropic"),
    ("GPT-6.5 is out", "OpenAI"),
    ("Meta releases Llama 5", "Meta"),
    ("Mira Murati's lab ships its first model", "Thinking Machines"),
])
def test_subjects(text, who):
    s = actors.subjects(text)
    assert (s[0].name if s else None) == who
