"""Importance: realistic days, checked by ordering, not just by numbers.

Scenarios come from anjali's asks: big-company launches (GPT-6.3, Anthropic) must top the feed,
drama involving major figures (a Jensen Huang controversy) is real news and must rank well, a small
creator's breakout result must not vanish, and low-signal noise ranks below all of them.
"""
from datetime import datetime, timedelta, timezone

from jobs import actors, importance
from jobs.models import Item

NOW = datetime(2026, 12, 12, 12, tzinfo=timezone.utc)


def it(source, url, title="", comments=None, score=None, ext=None):
    return Item(source=source, external_id=ext or url, url=url, title=title, comments=comments, score=score,
                posted_at=NOW - timedelta(hours=6))


def imp(items, name, one_liner="", heat=60, age_h=8, voices=0.0):
    return importance.compute(items, name, one_liner, heat, NOW - timedelta(hours=age_h), NOW, voices)


GPT63 = imp([it("rss", "https://openai.com/index/introducing-gpt-6-3-astra/", "Introducing GPT-6.3 Astra"),
             it("hn", "https://news.ycombinator.com/item?id=1", "GPT-6.3 Astra", comments=640, score=1300)],
            "GPT-6.3 Astra", "OpenAI releases GPT-6.3 Astra with a 2M-token context window", heat=76)

ANTHROPIC = imp([it("rss", "https://www.anthropic.com/news/claude-new", "Introducing a new Claude model"),
                 it("hn", "https://news.ycombinator.com/item?id=2", "Anthropic's new Claude model", comments=300, score=900),
                 it("x", "https://x.com/AnthropicAI/status/1", "Today we're releasing ...")],
                "New Claude model", "Anthropic launches a new Claude model with better coding", heat=55)

JENSEN = imp([it("hn", "https://news.ycombinator.com/item?id=3", "Jensen Huang under fire for remarks on AI jobs",
                 comments=520, score=800),
              it("reddit", "https://reddit.com/r/technology/comments/abc", "Nvidia CEO backlash", comments=900, score=4000),
              it("bsky", "https://bsky.app/profile/a/post/1", "Jensen Huang controversy")],
             "Jensen Huang remarks backlash", "Nvidia's CEO faces criticism over comments about AI and jobs", heat=72)

MATH = imp([it("x", "https://x.com/smallmath/status/9", "Counterexample to the sunflower conjecture bound"),
            it("hn", "https://news.ycombinator.com/item?id=4", "A counterexample to a recent conjecture bound",
               comments=180, score=420)],
           "Sunflower conjecture counterexample", "A small account's counterexample to a published bound", heat=58,
           voices=2.5)

PAPER = imp([it("arxiv", "https://arxiv.org/abs/2612.00001", "Sparse attention at 10M tokens"),
             it("github", "https://github.com/somelab/sparse10m", "somelab/sparse10m"),
             it("hn", "https://news.ycombinator.com/item?id=5", "Sparse attention at 10M tokens", comments=90, score=200)],
            "Sparse attention at 10M tokens", "A paper and code for linear-cost attention", heat=45)

SPAT = imp([it("hn", "https://news.ycombinator.com/item?id=6", "Indie founder's spat with a SaaS critic", comments=60, score=150),
            it("bsky", "https://bsky.app/profile/b/post/2", "the founder drama continues")],
           "Indie founder spat", "Two indie founders trade barbs over pricing", heat=64)

MEME = imp([it("hn", "https://news.ycombinator.com/item?id=7", "Show HN: I made an AI that rates sandwiches",
               comments=40, score=120),
            it("reddit", "https://reddit.com/r/singularity/comments/xyz", "AI sandwich rater lol", comments=30, score=300)],
           "AI sandwich rater", "A joke app that rates sandwiches", heat=80)


def score_of(x):
    return x[0]


def test_big_company_launches_are_must_know():
    for case in (GPT63, ANTHROPIC):
        value, parts = case
        assert parts.must_know and value >= 80 and parts.event_type == "launch"
    assert GPT63[1].first_party == "OpenAI" and ANTHROPIC[1].first_party == "Anthropic"


def test_full_day_ordering():
    ranked = sorted({"gpt63": GPT63, "anthropic": ANTHROPIC, "jensen": JENSEN, "math": MATH, "paper": PAPER,
                     "spat": SPAT, "meme": MEME}.items(), key=lambda kv: -score_of(kv[1]))
    order = [k for k, _ in ranked]
    assert set(order[:2]) == {"gpt63", "anthropic"}
    # Major-figure drama is real news: above the research paper and far above low-signal noise.
    assert order.index("jensen") < order.index("spat") and order.index("jensen") < order.index("meme")
    assert JENSEN[1].event_type == "drama" and JENSEN[1].about == "Nvidia"
    # The small creator's breakout result outranks noise that is merely loud.
    assert order.index("math") < order.index("meme") and order.index("math") < order.index("spat")
    # A hot joke app does not beat a real paper with code.
    assert order.index("paper") < order.index("meme")
    assert order[-2:] in (["spat", "meme"], ["meme", "spat"])


def test_drama_ranks_well_only_with_a_major_actor():
    assert JENSEN[0] >= 50
    assert SPAT[0] < 45 and SPAT[1].about is None and SPAT[1].event_type == "drama"


def test_loud_is_not_enough():
    assert MEME[1].attention > GPT63[1].attention       # the meme is hotter...
    assert MEME[0] < PAPER[0] < GPT63[0]                 # ...and still ranks below substance


def test_freshness_by_event_type():
    fresh, _ = imp([it("hn", "u1", comments=500), it("reddit", "u2", comments=500)], "Jensen Huang backlash",
                   "Nvidia CEO faces backlash", heat=70, age_h=2)
    stale, _ = imp([it("hn", "u1", comments=500), it("reddit", "u2", comments=500)], "Jensen Huang backlash",
                   "Nvidia CEO faces backlash", heat=70, age_h=72)
    assert stale < fresh * 0.4                                         # drama halves every 24h
    assert importance.freshness("policy", 72) > importance.freshness("drama", 72)
    assert importance.freshness("drama", 10_000) == importance.FRESHNESS_FLOOR


def test_must_know_needs_independent_confirmation_and_first_party():
    solo, parts = imp([it("rss", "https://openai.com/index/x/", "Introducing X")], "X", "OpenAI launches X", heat=10)
    assert not parts.must_know and solo < 80
    rumor, parts = imp([it("hn", "https://news.ycombinator.com/item?id=8", "Rumor: OpenAI to launch X", comments=200),
                        it("reddit", "https://reddit.com/r/a/comments/b", "OpenAI launch rumor", comments=100)],
                       "OpenAI X rumor", "Reports say OpenAI will launch X", heat=60)
    assert not parts.must_know and parts.first_party is None and parts.about == "OpenAI"


def test_event_types():
    k = importance.event_type
    assert k("Critical vulnerability in popular inference server (CVE-2026-1234)", set()) == "security"
    assert k("FTC sues over AI pricing practices", set()) == "policy"
    assert k("Bill Gates says AI will change work", set()) == "news"           # a person, not legislation
    assert k("Startup raises $2B to build chips", set()) == "funding"
    assert importance.event_weight("funding", "raises $2B") == 1.0
    assert k("Meta releases Llama 5", set()) == "launch"
    assert k("Sparse attention at scale", {"arxiv"}) == "research"
    assert k("somelab/sparse10m", {"github"}) == "open_source"
    assert k("Engineer fired after leaking roadmap", set()) == "drama"


def test_why_reads_in_plain_words():
    assert importance.why(GPT63[1]) == ["Official OpenAI news", "Launch", "2 independent sources"]
    assert importance.why(JENSEN[1])[:2] == ["Involves Nvidia", "Industry drama"]


def test_first_party_detection():
    fp = actors.first_party
    assert fp(["https://deepmind.google/discover/blog/x"]).name == "Google"
    assert fp(["https://github.com/openai/codex"]).name == "OpenAI"
    assert fp(["https://huggingface.co/meta-llama/Llama-5"]).name == "Meta"
    assert fp(["https://huggingface.co/someone/model"]) is None              # not Hugging Face's own news
    assert fp(["https://huggingface.co/blog/x"]).name == "Hugging Face"
    assert fp(["https://x.com/AnthropicAI/status/1"]).name == "Anthropic"
    assert fp(["https://x.com/randomperson/status/1"]) is None
    assert fp(["https://techcrunch.com/2026/openai-news"]) is None           # coverage, not the source
    assert fp(["https://github.com/somelab/repo", "https://openai.com/x"]).name == "OpenAI"


def test_subjects_are_case_sensitive_names():
    s = actors.subjects
    assert [a.name for a in s("Jensen Huang responds")] == ["Nvidia"]
    assert s("a meta-analysis of apple pie recipes") == []
    assert s("Claude Code gets plugins")[0].name == "Anthropic"
