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
    stale, _ = imp(old, "Jensen Huang backlash", "Nvidia CEO faces backlash", heat=5, first_seen_h=72)   # heat is 24h
    fresh, _ = imp(new, "Jensen Huang backlash", "Nvidia CEO faces backlash", heat=70, first_seen_h=2)
    assert stale < fresh * 0.4
    hot_old, _ = imp(old, "Jensen Huang backlash", "Nvidia CEO faces backlash", heat=90, first_seen_h=72)
    assert hot_old > fresh * 0.8                 # still hot today: heat says it is current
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


# --- Round 2 review: regression cases ------------------------------------------------------------

def _launch(one_liner, name="Claude Opus 5", u="https://www.anthropic.com/news/claude-opus-5", heat=80):
    return imp([hn(name, u, 1500, 800), reddit(f"{name} thoughts", u, 4000, 1200)], name, one_liner, heat=heat)


@pytest.mark.parametrize("one_liner", [
    "Anthropic's new flagship model, focused on coding and agents",     # no verb at all
    "Anthropic's new Claude release",
    "A faster, warmer update to Claude",
    "Anthropic releases Claude Opus 5, which could reshape agentic coding",   # a hedge in "why it matters"
    "Anthropic launches Claude Opus 5 and plans to bring it to Bedrock",
    "Anthropic launches Claude Opus 5, expected to lead coding benchmarks",
])
def test_major_launch_is_must_know_however_the_summary_is_worded(one_liner):
    v, p = _launch(one_liner)
    assert p.must_know and p.event_type == "launch" and v >= 90, (v, p)


def test_stale_launch_with_a_company_repo_expires():
    for days in (3.5, 6, 12):
        r = rss("https://openai.com/index/introducing-codex/", "Introducing Codex")
        r.posted_at = NOW - timedelta(days=days)
        items = [r, hn("Codex", "https://openai.com/index/introducing-codex/", 1500, 900, age_h=24 * days),
                 gh("openai/codex", 30000)]
        v, p = imp(items, "OpenAI Codex", "OpenAI launches Codex, a cloud coding agent", heat=10, first_seen_h=24 * days)
        assert not p.must_know and v < 40, (days, v)


def test_minor_first_party_posts_are_not_must_know():
    tips, p = imp([rss("https://blog.google/technology/ai/gemini-in-chrome-tips/", "5 ways to use Gemini in Chrome"),
                   hn("5 ways to use Gemini in Chrome", "https://blog.google/technology/ai/gemini-in-chrome-tips/", 25, 12)],
                  "Gemini in Chrome tips", "Google shares new ways to use Gemini in Chrome, now available to all", heat=30)
    assert not p.must_know and p.event_type == "news" and tips < 40
    teachers, p = imp([rss("https://openai.com/index/chatgpt-for-teachers/", "Introducing ChatGPT for Teachers"),
                       hn("ChatGPT for Teachers", "https://openai.com/index/chatgpt-for-teachers/", 120, 80)],
                      "ChatGPT for Teachers", "OpenAI launches a free ChatGPT plan for teachers", heat=35)
    assert not p.must_know and teachers < 60
    assert max(tips, teachers) < min(GPT63[0], ANTHROPIC[0]) - 30


def test_first_party_report_stays_visible_for_three_days():
    """A major company's own report that someone else picked up stays mid-list after heat moves on."""
    for age in (10, 30, 50):
        r = rss("https://www.anthropic.com/research/frontier-risk-report", "Anthropic Frontier Risk Report")
        r.posted_at = NOW - timedelta(hours=age)
        v, p = imp([r, hn("Anthropic's frontier risk report", "https://www.anthropic.com/research/frontier-risk-report",
                          300, 150, age_h=age - 1)],
                   "Anthropic frontier risk report", "Anthropic's report on risks from its frontier models", heat=5,
                   first_seen_h=age)
        assert p.event_type == "research" and v >= 50 and v > JENSEN[0] - 5, (age, v)
        assert v > SPAT[0] and v > MEME[0]


def test_coverage_path_when_a_partner_page_or_repo_is_linked():
    v, p = imp([hn("Google releases Gemma 4", "https://huggingface.co/blog/gemma4", 1200, 500),
                reddit("Gemma 4 released", "https://www.theverge.com/x", 3000, 800)],
               "Gemma 4", "Google releases Gemma 4 open models", heat=75)
    assert p.must_know and p.first_party == "Hugging Face" and p.about == "Google"
    _, p = imp([hn("Gemma 4", "https://huggingface.co/google/gemma-4-27b", 1200, 500),
                reddit("Google releases Gemma 4", "https://www.theverge.com/x", 3000, 800), gh("google-deepmind/gemma", 3000)],
               "Gemma 4", "Google releases Gemma 4 open models", heat=75)
    assert p.must_know and p.first_party == "Google"


def test_big_outage_ranks_high_whoever_it_is_from():
    v, p = imp([hn("Cloudflare is down", "https://www.cloudflarestatus.com/incidents/x", 3000, 2000),
                reddit("Half the internet is broken", "https://www.theverge.com/cf", 10000, 3000)],
               "Cloudflare down", "Cloudflare is down for many sites worldwide", heat=95, first_seen_h=5)
    assert p.event_type == "security" and p.about == "Cloudflare" and v >= 75
    assert v > JENSEN[0] + 20


def test_launch_hn_copilot_post_is_not_microsoft_news():
    v, p = imp([hn("Launch HN: Foo (YC W26) - Copilot for accountants", "https://foo.ai", 250, 180),
                reddit("Foo launches AI Copilot for accountants", "https://foo.ai", 200, 60)],
               "Foo launches Copilot for accountants", "YC startup Foo launches an AI Copilot for accountants", heat=60)
    assert not p.must_know and p.about is None and v < 35


@pytest.mark.parametrize("items,name,one_liner", [
    ([hn("Ask HN: What are you working on? (December 2026)", None, 400, 1200),
      reddit("What are you working on this week?", None, 300, 500)], "What are you working on",
     "Developers share their current side projects"),
    ([hn("How to fine-tune Llama 3 on a single GPU", "https://someblog.dev/ft", 900, 300),
      reddit("Great tutorial on fine-tuning Llama", "https://someblog.dev/ft", 1500, 200)], "Fine-tuning Llama on one GPU",
     "A popular tutorial on fine-tuning Llama 3 on a single GPU"),
    ([hn("Why I stopped using Claude Code", "https://blog.dev/x", 1200, 900),
      reddit("Why I stopped using Claude Code", "https://blog.dev/x", 2000, 700)], "Why I stopped using Claude Code",
     "An essay explaining why a developer quit Claude Code"),
    ([hn("10 AI tools every developer should know", "https://medium.com/x", 80, 40),
      reddit("10 AI tools", "https://medium.com/x", 300, 50)], "10 AI tools for developers", "A listicle of AI tools"),
])
def test_evergreen_threads_rank_below_news(items, name, one_liner):
    v, p = imp(items, name, one_liner, heat=75)
    assert p.event_type == "evergreen" and not p.must_know
    assert v < MATH[0] and v < JENSEN[0] - 15


@pytest.mark.parametrize("headline,kind", [
    ("Cloudflare is down", "security"),
    ("Post-mortem of the November 18 Cloudflare incident", "security"),
    ("Amazon Q extension shipped with malicious prompt", "security"),
    ("Mistral raises €1.7B led by ASML", "funding"),
    ("Meta invests $14.3B in Scale AI", "funding"),
    ("China bans Nvidia H20 purchases", "policy"),
    ("European Commission fines Apple €500M", "policy"),
    ("OpenAI is retiring GPT-4o", "product_change"),
    ("Apple's AI head leaves for Meta", "drama"),
    ("Nvidia stock drops 17% on DeepSeek fears", "news"),
    ("The launch of Apollo 11", "news"),
    ("Why Zig ships faster builds", "news"),
    ("fired up about Rust", "news"),
    ("Ruling out bugs with property testing", "news"),
    ("Banned words in technical writing", "news"),
    ("Congress of Rust developers", "news"),
    ("Open source funding is broken", "news"),
    ("Exploits sparsity for speed", "news"),
    ("A breach-of-contract bug in our billing", "news"),
    ("Claude Opus 5 is here", "launch"),
    ("Nvidia GTC 2026 keynote", "launch"),
])
def test_event_types_round2(headline, kind):
    assert importance.event_type(headline, set()) == kind


@pytest.mark.parametrize("text,who", [
    ("GPT-4o retirement", "OpenAI"), ("GPT-5-mini pricing", "OpenAI"), ("Llama-3.1-8B fine-tune", "Meta"),
    ("Qwen3 235B", "Alibaba"), ("Qwen2.5-Coder", "Alibaba"), ("DeepSeek-R1 paper", "DeepSeek"),
    ("Grok-4 benchmarks", "xAI"), ("Gemini-2.5-Pro", "Google"), ("Claude-3.5 Sonnet", "Anthropic"),
    ("Elon Musk sues Apple", "xAI"), ("Android 17 released", "Google"), ("Windows 12 Recall", "Microsoft"),
    ("WhatsApp outage", "Meta"), ("RTX 5090 connectors melt", "Nvidia"), ("Cloudflare outage hits ChatGPT", "Cloudflare"),
    ("Apple Pie Recipe", None), ("Copilot for aviation", None), ("Azure Sky photography", None),
    ("Gemini Season horoscope", None), ("Codex Alimentarius", None), ("Blackwell's bookshop", None),
    ("The Llama Who Learned", None), ("Rubin's theorem", None), ("The Oracle Problem", None),
    ("GitHub Copilot agent mode", "Microsoft"),
])
def test_subjects_round2(text, who):
    s = actors.subjects(text)
    assert (s[0].name if s else None) == who


def test_naive_datetimes_are_treated_as_utc():
    it = Item(source="hn", external_id="n", url="https://news.ycombinator.com/item?id=n", title="t",
              posted_at=datetime(2026, 12, 12, 6))
    v, _ = importance.compute([it], "x", None, 50, datetime(2026, 12, 12), NOW)
    assert v > 0


# --- Round 3 review: regression cases ------------------------------------------------------------

def test_how_to_threads_do_not_hide_a_major_launch():
    u = "https://blog.google/products/gemini/gemini-4/"
    v, p = imp([rss(u, "Introducing Gemini 4"), hn("Ask HN: Is Gemini 4 actually better?", None, 1500, 900),
                reddit("Gemini 4", u, 3000, 800)], "Gemini 4", "Google launches Gemini 4", heat=80)
    assert p.must_know and p.event_type == "launch"
    v, p = imp([rss("https://openai.com/index/gpt-7/", "Introducing GPT-7"), hn("GPT-7", "https://openai.com/index/gpt-7/", 1500, 900)],
               "GPT-7", "OpenAI launches GPT-7; here's how to use it", heat=80)
    assert p.must_know
    v, p = imp([hn("OpenAI launches GPT-7: how to get access", "https://www.theverge.com/x", 1500, 900),
                reddit("GPT-7 is out", "https://9to5mac.com/x", 4000, 1500)],
               "OpenAI launches GPT-7: how to get access", "Coverage of OpenAI's GPT-7 launch", heat=80)
    assert p.must_know and p.event_type == "launch"
    v, p = imp([hn("Lessons from Cloudflare's global outage", "https://blog.dev/cf", 1500, 900),
                reddit("Cloudflare outage lessons", "https://blog.dev/cf", 3000, 800)],
               "Lessons from Cloudflare's global outage", "What the Cloudflare outage teaches", heat=80)
    assert p.event_type == "security"


@pytest.mark.parametrize("u,title,name,one_liner", [
    ("https://openai.com/index/openai-residency-2027/", "OpenAI Residency 2027", "OpenAI Residency", "OpenAI's residency program for 2027"),
    ("https://www.anthropic.com/news/2026-review", "Anthropic's 2026 in review", "Anthropic 2026 review", "A look back at Anthropic's year"),
    ("https://blog.google/products/gemini/wendys/", "Gemini at Wendy's", "Gemini at Wendy's", "How a restaurant chain uses Gemini"),
])
def test_routine_company_posts_are_not_must_know(u, title, name, one_liner):
    v, p = imp([hn(title, u, 300, 150), reddit(title, u, 600, 200)], name, one_liner, heat=50)
    assert not p.must_know and v < 70, v


def test_official_floor_needs_a_real_event_and_engagement():
    for title, name in [("12 new games join the GeForce NOW lineup", "GeForce NOW games"),
                        ("Google responds to criticism of AI Overviews", "Google responds to criticism")]:
        u = "https://blogs.nvidia.com/blog/geforce-now-thursday/" if "GeForce" in title else "https://blog.google/x/"
        v, _ = imp([rss(u, title), hn(title, u, 60, 20)], name, title, heat=5)
        assert v < 50, (title, v)


@pytest.mark.parametrize("title,name", [
    ("Funny incident with my Roomba", "Roomba incident"),
    ("r/ChatGPT bans AI art posts", "Subreddit bans AI art"),
    ("School district investigating ChatGPT use", "School ChatGPT investigation"),
    ("I released a local LLM note app", "Local LLM note app"),
])
def test_mid_size_noise_does_not_get_the_breadth_floor(title, name):
    v, p = imp([hn(title, "https://blog.dev/x", 300, 150), reddit(title, "https://blog.dev/y", 1500, 400)],
               name, title, heat=72)
    assert v < 65 and not p.must_know, (title, v)


def test_comparisons_and_teasers_are_not_must_know():
    v, p = imp([hn("Tiny lab releases model that beats GPT-5", "https://tinylab.ai", 900, 600),
                reddit("Tiny lab beats GPT-5", "https://tinylab.ai", 3000, 900)],
               "Tiny lab model beats GPT-5", "A tiny lab releases a model that beats GPT-5", heat=80)
    assert not p.must_know
    v, p = imp([hn("Google teases Gemini 5", "https://www.theverge.com/x", 900, 600),
                reddit("Gemini 5 coming next month", "https://9to5google.com/x", 3000, 900)],
               "Gemini 5 tease", "Google teases Gemini 5, coming next month", heat=80)
    assert not p.must_know


@pytest.mark.parametrize("headline,kind", [
    ("Linear probes reveal a truth direction", "news"),
    ("Researchers investigate scaling laws", "news"),
    ("Antitrust probe into Nvidia", "policy"),
    ("Incident.io raises $50M", "funding"),
    ("PagerDuty incident response for LLM agents", "news"),
    ("Malicious prompts: a taxonomy", "news"),
    ("New ransomware uses Claude", "security"),
    ("Gemini is down to 3 dollars", "news"),
    ("Elon Musk launches attack on Wikipedia", "news"),
    ("Apple drops support for Intel Macs", "product_change"),
])
def test_event_types_round3(headline, kind):
    assert importance.event_type(headline, set()) == kind


@pytest.mark.parametrize("text,who", [
    ("Context Windows explained", None), ("Windows 12 ships", "Microsoft"), ("Big Apple tech scene", None),
    ("A100 prices crash", "Nvidia"), ("r/ChatGPT bans AI art", None),
])
def test_subjects_round3(text, who):
    s = actors.subjects(text)
    assert (s[0].name if s else None) == who


# --- Real stored days (backtest, Dec 9-12): regression cases --------------------------------------

def test_first_party_explainer_is_not_a_launch():
    """OpenAI's "How much water and electricity does AI use?" was must-know as an inferred launch."""
    u = "https://openai.com/index/how-much-water-and-electricity-does-ai-use"
    v, p = imp([rss(u, "How much water and electricity does AI use?"),
                hn("How much water and electricity does AI use?", u, 260, 282)],
               "AI Sustainability Metrics", "Research analyzing the energy and water consumption of large language models",
               heat=78)
    assert not p.must_know and p.event_type != "launch" and 45 <= v < 75, v


def test_unpicked_first_party_report_still_shows_mid_list():
    """Anthropic's risk report update: its own post plus an 11-point HN repost, heat 0 by the next day."""
    u = "https://www.anthropic.com/news/risk-report-updates"
    r = rss(u, "Updating the alignment and AI R&D risk assessments from our August Risk Report")
    r.posted_at = NOW - timedelta(hours=30)
    v, p = imp([r, hn(r.title, u, 11, 1, age_h=29)], "Anthropic Risk Report Updates",
               "Anthropic updated its assessments on catastrophic misalignment and AI R&D risks", heat=0, first_seen_h=30)
    assert p.event_type == "research" and v >= 40 and v > SPAT[0] and v > MEME[0], v
    r.posted_at = NOW - timedelta(hours=60)
    v, _ = imp([r, hn(r.title, u, 11, 1, age_h=59)], "Anthropic Risk Report Updates", "…", heat=0, first_seen_h=60)
    assert v < 40                                 # after two days without pickup it settles


def test_company_repo_reads_as_released_not_official_news():
    v, p = imp([gh("facebookresearch/universal-brain", 1405),
                hn("Meta's Universal Brain Model", "https://news.ycombinator.com/x", 336, 223)],
               "Universal Brain Model", "A foundation model encoding five neuroimaging modalities", heat=92)
    assert importance.why(p)[0] == "Released by Meta"


def test_hot_topic_with_old_items_is_current():
    """Cohere Transcribe 2.0: models posted days ago, still trending on HF today (heat 88)."""
    m = Item(source="hf", external_id="CohereLabs/cohere-transcribe-2.0",
             url="https://huggingface.co/CohereLabs/cohere-transcribe-2.0", title="CohereLabs/cohere-transcribe-2.0",
             score=590, posted_at=NOW - timedelta(days=8), fetched_at=NOW - timedelta(hours=1))
    v, p = imp([m, hn("Cohere Transcribe 2.0", "https://huggingface.co/CohereLabs/cohere-transcribe-2.0", 22, 5, age_h=120)],
               "Cohere Transcribe 2.0", "Open-source ASR models for speech transcription", heat=88, first_seen_h=200)
    assert p.freshness >= 0.88


def test_paper_listings_are_one_source_for_visibility():
    from jobs import score
    paper = [arxiv("2612.1", "A paper"), Item(source="hf", external_id="paper:2612.1", url="https://huggingface.co/papers/2612.1",
                                               title="A paper")]
    assert score.source_families(paper) == 1                   # arXiv + HF Papers: still one source
    assert score.source_families([*paper, gh("lab/code")]) == 2  # code or a thread makes it two


def test_major_product_under_active_attack_ranks_before_hn_notices():
    title = "Critical Windows vulnerability is under mass exploitation by a hacker"
    v, p = imp([hn(title, "https://arstechnica.com/security/x", 18, 1)], "NemesIIS Vulnerability",
               "A critical Windows flaw is seeing widespread exploitation across many organizations.", heat=10)
    assert p.event_type == "security" and p.about == "Microsoft"
    assert v >= 45 and not p.must_know
    # A plain bug report, or the same attack on an unknown product, gets no floor.
    v, _ = imp([hn("Windows bug makes the taskbar flicker", "https://example.com/x", 18, 1)],
               "Taskbar flicker", "A Windows bug makes the taskbar flicker.", heat=10)
    assert v < 45
    v, _ = imp([hn("Zero-day in TinyCMS under active exploitation", "https://example.com/y", 18, 1)],
               "TinyCMS zero-day", "A TinyCMS zero-day is under active exploitation.", heat=10)
    assert v < 45


def test_exploited_floor_is_narrow():
    # Jailbreaks "in the wild" and patch notes don't count; the topic itself must say it's exploited.
    for title in ("Claude jailbreak spotted in the wild", "Apple patches zero-day in Safari"):
        v, _ = imp([hn(title, "https://example.com/z", 18, 1)], title, title, heat=10)
        assert v < 45, title
    # Title Case headlines still name Microsoft.
    v, p = imp([hn("Windows Vulnerability Under Active Exploitation", "https://example.com/w", 18, 1)],
               "Windows Vulnerability Under Active Exploitation", "", heat=10)
    assert p.about == "Microsoft" and v >= 45


def test_exploited_floor_never_caps_the_breadth_floor():
    t = "Critical IIS flaw under active exploitation"
    v, _ = imp([hn(t, "https://arstechnica.com/a", 1500, 900, age_h=3),
                reddit("Windows Server zero-day exploited", "https://bleepingcomputer.com/b", 6000, 2000, age_h=3),
                hn("IIS worm spreading", "https://theregister.com/c", 900, 500, age_h=2)],
               "IIS exploitation wave", t, heat=95)
    assert v >= 70


def test_follow_up_blog_post_does_not_restart_the_must_know_window():
    """Live, Dec 14: GPT-6.3 Astra (announced Dec 11, 19:00, heat 0) stayed must-know #1 because a link-blog
    post on Dec 13 linked the announcement. The 72 hours count from the announcement and threads about it."""
    url = "https://openai.com/index/introducing-gpt-6-3-astra/"
    def at(h, **kw):
        return {**kw, "posted_at": NOW - timedelta(hours=h)}
    items = [Item(source="rss", external_id="o", url=url, title="Introducing GPT-6.3 Astra", **at(75)),
             Item(source="hn", external_id="h", url="https://news.ycombinator.com/item?id=1", title="GPT-6.3 Astra",
                  body=url, score=1722, comments=972, **at(75)),
             Item(source="news", external_id="c", url="https://www.cnbc.com/2026/12/11/astra.html",
                  title="OpenAI announces GPT-6.3 Astra", **at(75)),
             Item(source="news", external_id="s", url="https://simonwillison.net/2026/Dec/13/astra-is-a-beast/",
                  title="GPT-6.3 Astra is a beast at video creation", body=f"<a href='{url}'>launch</a>", **at(17))]
    value, parts = importance.compute(items, "GPT-6.3 Astra", "OpenAI's new flagship model", 0.0,
                                      NOW - timedelta(hours=75), NOW, voice_weight=6.0)   # Signal voices, last 3 days
    assert parts.first_party == "OpenAI" and not parts.must_know and value < 80


def test_launch_seen_only_through_articles_linking_it_is_still_must_know():
    """No Anthropic feed: press and link blogs link the announcement, the HN thread links the press."""
    ann = "https://www.anthropic.com/news/claude-opus-6"
    tc = "https://techcrunch.com/2026/12/12/anthropic-claude-opus-6/"
    sw = "https://simonwillison.net/2026/Dec/12/claude-opus-6/"
    items = [Item(source="news", external_id="tc", url=tc, title="Anthropic launches Claude Opus 6",
                  body=f"<a href='{ann}'>announced</a>", posted_at=NOW - timedelta(hours=5)),
             Item(source="news", external_id="sw", url=sw, title="Claude Opus 6",
                  body=f"<a href='{ann}'>post</a>", posted_at=NOW - timedelta(hours=3)),
             hn("Anthropic launches Claude Opus 6", tc, 900, 420, age_h=4),
             reddit("Claude Opus 6 is out", sw, 2000, 600)]
    value, parts = imp(items, "Claude Opus 6", "Anthropic launches Claude Opus 6", heat=20)
    assert parts.must_know and value >= 80


def test_signal_voices_alone_do_not_keep_an_old_launch_noticed():
    url = "https://openai.com/index/introducing-gpt-6-3-astra/"
    items = [Item(source="rss", external_id="o", url=url, title="Introducing GPT-6.3 Astra",
                  posted_at=NOW - timedelta(hours=60)),
             hn("GPT-6.3 Astra", url, 1722, 972, age_h=60),
             Item(source="news", external_id="c", url="https://www.cnbc.com/2026/12/10/astra.html",
                  title="OpenAI announces GPT-6.3 Astra", posted_at=NOW - timedelta(hours=60))]
    _, quiet = imp(items, "GPT-6.3 Astra", "OpenAI's new flagship model", heat=0, first_seen_h=60, voices=20.0)
    assert not quiet.must_know
