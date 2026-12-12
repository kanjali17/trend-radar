"""Bug-regression properties for the importance score (jobs/importance.py, jobs/actors.py).

Each test pins one review finding from PR 27 (rounds 1 to 3, e09242a, f155c09, c0a8d8c) or the
backtest tuning (126992e). It fails on the code just before the fix and passes now.
"""
import itertools
from datetime import datetime, timedelta, timezone

from hypothesis import assume, example, given
from hypothesis import strategies as st

from jobs import actors, importance
from jobs.models import Item

NOW = datetime(2026, 12, 12, 12, tzinfo=timezone.utc)
_ids = itertools.count(1)

# Words that name no company and trigger no event rule, to put a phrase in varied surroundings.
FILLER = ["notes", "on", "the", "thoughts", "about", "our", "small", "team", "week", "simple", "ideas",
          "some", "in", "practice", "my", "with", "and", "a", "for", "lessons", "learned"]
filler = st.lists(st.sampled_from(FILLER), max_size=4).map(" ".join)


def framed(phrase, pre, post):
    return " ".join(p for p in (pre.capitalize(), phrase, post) if p)


def event_type(text):
    try:
        return importance.event_type(text, set())
    except TypeError:                     # pragma: no cover - older signature
        return importance.event_type(text, set(), False)


def rss(url, title="", age_h=7):
    return Item(source="rss", external_id=url, url=url, title=title, posted_at=NOW - timedelta(hours=age_h))


def hn(title, link=None, points=100, comments=50, age_h=6, posted=None):
    i = next(_ids)
    return Item(source="hn", external_id=str(i), url=f"https://news.ycombinator.com/item?id={i}", title=title,
                body=link, score=points, comments=comments, posted_at=posted or NOW - timedelta(hours=age_h))


def reddit(title, link=None, points=500, comments=200, age_h=6):
    i = next(_ids)
    return Item(source="reddit", external_id=str(i), url=f"https://reddit.com/r/x/comments/{i}", title=title,
                body=link, score=points, comments=comments, posted_at=NOW - timedelta(hours=age_h))


def gh(repo, fetched_h=1, posted_days=30):
    return Item(source="github", external_id=repo, url=f"https://github.com/{repo}", title=repo, stars=900,
                fetched_at=NOW - timedelta(hours=fetched_h), posted_at=NOW - timedelta(days=posted_days))


def imp(items, name, one_liner="", heat=60.0, first_seen_h=8.0, now=NOW):
    return importance.compute(items, name, one_liner, heat, now - timedelta(hours=first_seen_h), now, 0.0)


slug = st.from_regex(r"[a-z]{3,10}(-[a-z0-9]{2,6}){0,2}", fullmatch=True)


# ---------- Round 1 (e09242a) ----------

@given(slug=slug, points=st.integers(100, 3000), comments=st.integers(50, 900))
@example(slug="claude-opus-5", points=900, comments=420)
def test_first_party_is_read_from_outbound_links(slug, points, comments):
    """e09242a (1): first-party detection read only item URLs, so an Anthropic launch seen through HN and
    Reddit links to anthropic.com had no first party."""
    link = f"https://www.anthropic.com/news/{slug}"
    _, parts = imp([hn("Claude launch", link, points, comments), reddit("Anthropic launch", link)],
                   "Claude launch", "Anthropic launches a new model")
    assert parts.first_party == "Anthropic"


@given(points=st.integers(0, 9), comments=st.integers(0, 9), heat=st.floats(0, 40))
@example(points=3, comments=0, heat=30.0)
def test_a_dead_repost_does_not_make_a_company_post_must_know(points, comments, heat):
    """e09242a (2): any OpenAI blog post with a dead HN repost (a few points, no talk) scored 80+."""
    url = "https://openai.com/index/introducing-gpt-6-3/"
    value, parts = imp([rss(url, "Introducing GPT-6.3"), hn("GPT-6.3", url, points, comments)],
                       "GPT-6.3", "OpenAI releases GPT-6.3", heat=heat)
    assert not parts.must_know and value < 80


@given(first_seen_h=st.floats(8, 24 * 120))
@example(first_seen_h=24 * 60.0)
def test_freshness_counts_from_the_current_burst_not_the_topics_first_day(first_seen_h):
    """e09242a (3): age was measured from the topic's first day, so a launch today on a months-old topic
    ("Claude Code") was crushed by freshness."""
    link = "https://www.anthropic.com/news/claude-code-2"
    items = [hn("Claude Code 2", link, 800, 300, age_h=5), reddit("Claude Code 2 is out", link, age_h=4)]
    fresh, _ = imp(items, "Claude Code", "Anthropic launches Claude Code 2", first_seen_h=8)
    old, _ = imp(items, "Claude Code", "Anthropic launches Claude Code 2", first_seen_h=first_seen_h)
    assert old == fresh


ROUND1_MISFIRES = {"Generation at 900 tokens/sec": "policy", "My weekend hack": "security",
                   "Exploiting sparsity in attention": "security", "LLM-as-a-judge benchmark": "policy",
                   "This raises questions": "funding", "Reducing the blast radius": "drama",
                   "Introduction to transformers": "launch", "Proof of concept": "research",
                   "Case study: scaling": "research"}


@given(phrase=st.sampled_from(sorted(ROUND1_MISFIRES)), pre=filler, post=filler)
@example(phrase="Generation at 900 tokens/sec", pre="", post="")
def test_round1_headline_phrases_do_not_misfire(phrase, pre, post):
    """e09242a (4): "tokens/sec" read as the SEC, "weekend hack" as security, "raises questions" as
    funding, "Introduction to" as a launch, and so on."""
    assert event_type(framed(phrase, pre, post)) != ROUND1_MISFIRES[phrase]


ROUND1_ALIASES = ["Meta-learning", "Cursor-based", "Perplexity-based", "Claude Shannon", "Gemini protocol",
                  "Amazon rainforest", "Nikola Tesla", "Codex Seraphinianus", "Grok the"]


@given(phrase=st.sampled_from(ROUND1_ALIASES), pre=filler, post=filler)
@example(phrase="Meta-learning", pre="", post="")
def test_round1_everyday_names_are_not_companies(phrase, pre, post):
    """e09242a (6): Meta-learning, Cursor-based, Claude Shannon, Nikola Tesla and friends matched companies."""
    assert actors.subjects(framed(phrase, pre, post)) == []


USER_CONTENT = ["https://chatgpt.com/share/{s}", "https://community.openai.com/t/{s}/1",
                "https://docs.google.com/document/d/{s}", "https://apps.apple.com/app/{s}",
                "https://github.com/openai/codex/issues/{n}", "https://x.com/{s}/status/{n}",
                "https://play.google.com/store/apps/details?id={s}"]


@given(template=st.sampled_from(USER_CONTENT), s=st.from_regex(r"[a-z]{4,12}", fullmatch=True),
       n=st.integers(1, 10**6))
@example(template="https://chatgpt.com/share/{s}", s="abcd", n=1)
def test_user_content_on_company_hosts_is_not_first_party(template, s, n):
    """e09242a (7): chat shares, forums, Google Docs, app store pages, GitHub issues and personal X
    accounts on company hosts counted as the company's own announcement."""
    assume(s not in {h for a in actors.ACTORS for h in getattr(a, "handles", ())})
    assert actors.owner_of_url(template.format(s=s, n=n)) is None


# 21 quiet threads and one that says what happened: only the busiest titles should be read.
ORDER_ITEMS = [hn(f"Thoughts on chips part {i}", None, 10 + i, 1) for i in range(21)] + \
    [hn("Nvidia launches Blackwell Ultra", None, 900, 400)]


@given(st.permutations(range(len(ORDER_ITEMS))))
@example(list(range(len(ORDER_ITEMS))))
def test_importance_does_not_depend_on_item_order(order):
    """e09242a (10): titles were read in storage order (first 20), so the same topic could score differently."""
    base = imp(sorted(ORDER_ITEMS, key=lambda it: -(it.score or 0)), "Chips", "")
    assert imp([ORDER_ITEMS[i] for i in order], "Chips", "") == base


@given(word=st.sampled_from(["Rumor:", "Reportedly,", "Reports say", "Rumoured:"]))
@example(word="Rumor:")
def test_rumours_are_never_must_know(word):
    """e09242a (10): a rumoured launch could be must-know."""
    url = "https://openai.com/index/gpt-7/"
    _, parts = imp([rss(url, "GPT-7"), hn("GPT-7", url, 2000, 900), reddit("GPT-7", url)],
                   f"{word} OpenAI launches GPT-7", f"{word} OpenAI launches GPT-7", heat=90)
    assert not parts.must_know


# ---------- Round 2 (f155c09) ----------

@given(major=st.integers(5, 9), minor=st.integers(0, 9))
@example(major=6, minor=3)
def test_a_tier1_companys_verbless_announcement_is_a_launch(major, minor):
    """f155c09 (1): "GPT-6.3" from OpenAI's own blog, with no verb, scored as plain news."""
    url = f"https://openai.com/index/gpt-{major}-{minor}/"
    _, parts = imp([rss(url, f"GPT-{major}.{minor}"), hn(f"GPT-{major}.{minor}", url, 1500, 700)],
                   f"GPT-{major}.{minor}", "", heat=80)
    assert parts.event_type == "launch"


@given(ann_days=st.floats(4, 30), fetched_h=st.floats(0, 3))
@example(ann_days=6.0, fetched_h=0.5)
def test_must_know_expires_even_when_a_company_repo_is_refetched(ann_days, fetched_h):
    """f155c09 (2): repos are re-fetched every run, so a topic with a company repo stayed must-know forever."""
    url = "https://openai.com/index/introducing-codex-2/"
    age = ann_days * 24
    items = [rss(url, "Introducing Codex 2", age_h=age), hn("Codex 2", url, 1500, 600, age_h=age),
             gh("openai/codex", fetched_h=fetched_h, posted_days=ann_days)]
    _, parts = imp(items, "Codex 2", "OpenAI launches Codex 2", heat=40, first_seen_h=age)
    assert not parts.must_know


@given(points=st.integers(20, 49), comments=st.integers(10, 19))
@example(points=30, comments=12)
def test_minor_first_party_posts_are_not_must_know(points, comments):
    """f155c09 (3): "5 ways to use Gemini in Chrome" with a small HN thread was must-know (HN floor was 20)."""
    url = "https://blog.google/products/gemini/gemini-in-chrome-tips/"
    _, parts = imp([rss(url, "5 ways to use Gemini in Chrome"), hn("Gemini in Chrome", url, points, comments)],
                   "Gemini in Chrome", "Google launches Gemini in Chrome", heat=50)
    assert not parts.must_know


VERSIONED = {"GPT-{v}o": "OpenAI", "Qwen{v}": "Alibaba", "DeepSeek-R{v}": "DeepSeek",
             "Llama-{v}.1-8B": "Meta", "Grok-{v}": "xAI"}


@given(template=st.sampled_from(sorted(VERSIONED)), v=st.integers(1, 9), post=filler)
@example(template="GPT-{v}o", v=4, post="")
def test_versioned_model_names_name_their_company(template, v, post):
    """f155c09 (5): GPT-4o, Qwen3, DeepSeek-R1, Llama-3.1-8B, Grok-4 matched no company."""
    names = [a.name for a in actors.subjects(f"{template.format(v=v)} {post}".strip())]
    assert names[:1] == [VERSIONED[template]]


@given(company=st.sampled_from(["Cloudflare", "GitHub", "AWS", "Slack", "OpenAI"]),
       how=st.sampled_from(["is down", "outage", "is down for many users"]))
@example(company="Cloudflare", how="is down")
def test_outages_are_security_news(company, how):
    """f155c09 (7): "Cloudflare is down" was plain news and ranked by luck."""
    assert event_type(f"{company} {how}") == "security"


ROUND2_ALIASES = ["Apple Pie", "Azure Sky", "Gemini Season", "Codex Alimentarius", "Blackwell's",
                  "Rubin's theorem", "The Oracle Problem"]
ROUND2_MISFIRES = {"Launch HN: Copilot for X": "launch", "Stock drops after earnings": "launch",
                   "Fired up about Rust": "drama", "Ruling out a bug": "policy", "Banned words list": "policy",
                   "Open source funding": "funding"}


@given(phrase=st.sampled_from(ROUND2_ALIASES), pre=filler, post=filler)
@example(phrase="Apple Pie", pre="", post="")
def test_round2_common_words_are_not_companies(phrase, pre, post):
    """f155c09 (8): Apple Pie, Azure Sky, Gemini Season, The Oracle Problem matched companies."""
    assert actors.subjects(framed(phrase, pre, post)) == []


@given(phrase=st.sampled_from(sorted(ROUND2_MISFIRES)), post=filler)
@example(phrase="Stock drops after earnings", post="")
def test_round2_event_rules_do_not_misfire(phrase, post):
    """f155c09 (8): "stock drops" was a launch, "fired up" drama, "Ruling out" and "Banned words" policy."""
    assert event_type(framed(phrase, "", post)) != ROUND2_MISFIRES[phrase]


@given(title=st.sampled_from(["Ask HN: what are you working on", "How to fine-tune a small model",
                              "A visual guide to attention", "Tell HN: my side project"]))
@example(title="Ask HN: what are you working on")
def test_ask_hn_and_tutorials_rank_as_evergreen(title):
    """f155c09 (9): Ask HN threads, tutorials and essays ranked as news."""
    _, parts = imp([hn(title, None, 400, 300), reddit(title, None, 300, 100)], title, "")
    assert parts.event_type == "evergreen"


@given(hours=st.lists(st.floats(1, 60), min_size=1, max_size=4))
@example(hours=[5.0])
def test_naive_timestamps_are_read_as_utc(hours):
    """f155c09 (11): a naive posted_at crashed the comparison with an aware `now`."""
    aware = [hn("Nvidia ships a chip", None, 300, 100, posted=NOW - timedelta(hours=h)) for h in hours]
    naive = [hn("Nvidia ships a chip", None, 300, 100, posted=(NOW - timedelta(hours=h)).replace(tzinfo=None))
             for h in hours]
    assert imp(naive, "Nvidia chip", "") == imp(aware, "Nvidia chip", "")


@given(n=st.integers(1, 4), points=st.integers(0, 49), comments=st.integers(0, 19))
@example(n=1, points=5, comments=0)
def test_dead_reposts_do_not_count_as_corroboration(n, points, comments):
    """f155c09 (11): corroboration counted every source family, so ignored reposts looked like confirmation."""
    base = [hn("Mistral ships a model", None, 400, 100), gh("mistralai/mistral-next", posted_days=1)]
    dead = [reddit("Mistral model", None, points, comments) for _ in range(n)]
    _, p0 = imp(base, "Mistral model", "")
    _, p1 = imp(base + dead, "Mistral model", "")
    assert p1.corroboration == p0.corroboration


# ---------- Round 3 (c0a8d8c) ----------

@given(suffix=st.sampled_from(["how to use it", "a guide to the new API", "Ask HN reactions inside"]))
@example(suffix="how to use it")
def test_evergreen_wording_cannot_hide_a_tier1_launch(suffix):
    """c0a8d8c (1): "how to" or "Ask HN" in a summary turned a real tier-1 launch into evergreen."""
    url = "https://www.anthropic.com/news/claude-opus-5"
    _, parts = imp([rss(url, "Claude Opus 5"), hn("Claude Opus 5", url, 1500, 700), reddit("Claude Opus 5", url)],
                   "Claude Opus 5", f"Anthropic launches Claude Opus 5, {suffix}", heat=85)
    assert parts.event_type == "launch"


@given(case=st.sampled_from([("https://blog.google/company-news/gemini-at-wendys/", "Gemini at Wendy's"),
                             ("https://openai.com/index/openai-residency/", "OpenAI Residency"),
                             ("https://openai.com/index/2026-in-review/", "OpenAI 2026 in review")]),
       points=st.integers(100, 400), heat=st.floats(0, 55))
@example(case=("https://openai.com/index/openai-residency/", "OpenAI Residency"), points=150, heat=40.0)
def test_routine_company_posts_are_not_must_know(case, points, heat):
    """c0a8d8c (2): the verbless-launch fallback made routine company posts must-know."""
    url, name = case
    _, parts = imp([rss(url, name), hn(name, url, points, 60)], name, "", heat=heat)
    assert not parts.must_know


ROUND3_MISFIRES = {"Linear probes for features": "policy", "We investigate scaling laws": "policy",
                   "Incident.io raises nothing": "security", "Malicious prompts in datasets": "security"}


@given(phrase=st.sampled_from(sorted(ROUND3_MISFIRES)), post=filler)
@example(phrase="Linear probes for features", post="")
def test_round3_broadened_rules_do_not_misfire(phrase, post):
    """c0a8d8c (5): "linear probes" and "investigate scaling laws" were policy, "malicious prompts" security."""
    assert event_type(framed(phrase, "", post)) != ROUND3_MISFIRES[phrase]


@given(phrase=st.sampled_from(["Big Apple", "r/ChatGPT", "B100", "Windows"]), pre=filler, post=filler)
@example(phrase="Big Apple", pre="", post="")
def test_round3_lookalike_names_are_not_companies(phrase, pre, post):
    """c0a8d8c (6): "Windows", "Big Apple", "B100" and "r/ChatGPT" matched companies."""
    assert actors.subjects(framed(phrase, pre, post)) == []


@given(lab=st.from_regex(r"[A-Z][a-z]{3,8} Labs", fullmatch=True),
       model=st.sampled_from(["GPT-5", "Claude Opus 4", "Gemini 3"]))
@example(lab="Tiny Labs", model="GPT-5")
def test_beating_a_big_model_does_not_make_its_company_the_subject(lab, model):
    """c0a8d8c (7): "Tiny lab beats GPT-5" credited OpenAI and could reach must-know via coverage."""
    title = f"{lab} launches a model that beats {model}"
    _, parts = imp([hn(title, "https://tinylab.example/post", 900, 400), reddit(title, None, 900, 300)],
                   title, "", heat=90)
    assert not parts.must_know


@given(word=st.sampled_from(["teases", "is coming next month", "teased"]))
@example(word="teases")
def test_teasers_are_speculative(word):
    """c0a8d8c (8): "teases" and "coming next month" counted as a real launch."""
    url = "https://openai.com/index/gpt-7-preview/"
    head = f"OpenAI {word} GPT-7" if "coming" not in word else f"OpenAI GPT-7 {word}"
    _, parts = imp([rss(url, head), hn(head, url, 2000, 900), reddit(head, url)], head, head, heat=90)
    assert not parts.must_know


# ---------- Backtest tuning (126992e) ----------

@given(q=st.sampled_from(["How much water and electricity does AI use?", "Why do models hallucinate?",
                          "What is a context window?"]))
@example(q="How much water and electricity does AI use?")
def test_a_company_explainer_is_not_a_launch(q):
    """126992e (1): OpenAI's "How much water and electricity does AI use?" was must-know as an inferred launch."""
    url = "https://openai.com/index/ai-water-electricity/"
    _, parts = imp([rss(url, q), hn(q, url, 600, 400), reddit(q, url)], q, "", heat=70)
    assert parts.event_type != "launch" and not parts.must_know


@given(ann_h=st.floats(1, 47), heat=st.floats(0, 5))
@example(ann_h=20.0, heat=0.0)
def test_a_tier1_companys_own_report_stays_visible_for_two_days(ann_h, heat):
    """126992e (2): Anthropic's risk report (11-point HN repost, heat 0 next day) sank to rank 26-32."""
    url = "https://www.anthropic.com/news/frontier-safety-report"
    value, _ = imp([rss(url, "Frontier safety research report", age_h=ann_h),
                    hn("Anthropic safety report", url, 11, 2, age_h=ann_h)],
                   "Anthropic safety research report", "Anthropic publishes new safety research", heat=heat,
                   first_seen_h=ann_h)
    assert value >= 40


@given(heat=st.floats(0, 100), posted_days=st.floats(2, 60))
@example(heat=88.0, posted_days=5.0)
def test_freshness_is_never_below_attention(heat, posted_days):
    """126992e (3): hot topics with older items (Cohere Transcribe at heat 88) were crushed by freshness."""
    items = [Item(source="hf", external_id="CohereLabs/transcribe", url="https://huggingface.co/CohereLabs/transcribe",
                  title="transcribe", likes=900, fetched_at=NOW, posted_at=NOW - timedelta(days=posted_days)),
             hn("Cohere Transcribe", "https://huggingface.co/CohereLabs/transcribe", 300, 100, age_h=posted_days * 24)]
    _, parts = imp(items, "Cohere Transcribe", "", heat=heat, first_seen_h=posted_days * 24)
    assert parts.freshness >= heat / 100 - 1e-9


@given(repo=st.sampled_from(["facebookresearch/sam-4", "meta-llama/llama-5"]))
@example(repo="meta-llama/llama-5")
def test_a_company_repo_reads_released_by_not_official_news(repo):
    """126992e (4): a company repo with no announcement read "Official Meta news"."""
    _, parts = imp([gh(repo, posted_days=1), hn(repo, f"https://github.com/{repo}", 300, 100)], repo, "")
    assert parts.first_party == "Meta"
    assert importance.why(parts)[0] == "Released by Meta"
