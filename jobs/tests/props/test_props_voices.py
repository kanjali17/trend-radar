"""Bug-regression properties for the voice filter (jobs/voices.py).

Each test pins one bug we fixed; it fails on the code just before the fix and passes now.
"""
from datetime import datetime, timedelta, timezone

from hypothesis import assume, example, given
from hypothesis import strategies as st

from jobs import voices
from jobs.voices import Author, Post

NOW = datetime(2026, 12, 12, tzinfo=timezone.utc)
OLD = NOW - timedelta(days=5 * 365)
SOLID_TAIL = "Ran it on our eval set: 71% vs 64% last month, latency doubled on long contexts."


def x_author(**kw):
    base = dict(source="x", handle="someone", bio="ML engineer at a robotics startup", followers=4_000,
                following=600, listed=40, created_at=OLD)
    return Author(**{**base, **kw})


def post(text, author=None, links=(), ext="1", **kw):
    return Post(source="x", external_id=ext, url=f"https://x.com/a/status/{ext}", text=text,
                author=author or x_author(), links=list(links), **kw)


words = st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=3, max_size=9)


# 9f12d28 / PR 15 finding 1: link-only posts about different papers collapsed into one "duplicate".
@given(ids=st.lists(st.integers(10000, 99999), min_size=2, max_size=6, unique=True),
       caption=st.sampled_from(["", "New paper:", "Worth a read", "New paper out today on sparse attention for long video, short summary below"]))
def test_posts_linking_different_papers_are_not_duplicates(ids, caption):
    posts = []
    for i in ids:
        url = f"https://arxiv.org/abs/2612.{i}"
        posts.append(post(f"{caption} {url}".strip(), links=[url], ext=str(i)))
    kept, receipt = voices.screen(posts, NOW)
    assert receipt["duplicate"] == 0 and len(kept) == len(ids)


# 9f12d28 / PR 15 finding 2: ordinary tech phrasing ("code execution", "DM me", "pump through") counted as spam.
@given(phrase=st.sampled_from([
    "Claude can now use code execution in the API, so the agent runs its own tests",
    "Hiring research engineers for our inference team, DM me if you have shipped CUDA kernels",
    "With the new scheduler the cluster can pump through twice the jobs",
    "You can use code interpreter mode to check the numbers",
]))
@example(phrase="Hiring research engineers for our inference team, DM me if you have shipped CUDA kernels")
def test_tech_phrasing_without_promo_is_not_spam(phrase):
    v = voices.judge(post(f"{phrase}. {SOLID_TAIL}"), NOW)
    assert v.reject not in ("spam", "bait", "promo"), v


BAIT_TEMPLATES = [
    "Comment {q}AGENT{q} and I{a}ll DM you the full guide to shipping agents in production.",
    "Reply with your email and I{a}ll DM you the full guide to shipping agents in production.",
    "You{a}re not ready for what this new agent framework does to your whole dev workflow.",
    "Nobody{a}s talking about this new release and it will change how every team writes code.",
]


# 9f12d28 / PR 15 finding 3: curly quotes and contractions ("I’ll", "Nobody’s") let bait through.
@given(template=st.sampled_from(BAIT_TEMPLATES), a=st.sampled_from(["'", "’"]),
       q=st.sampled_from(["'", '"', "“", "‘"]))
@example(template=BAIT_TEMPLATES[0], a="’", q="“")
def test_bait_is_bait_whatever_the_apostrophe(template, a, q):
    text = template.format(a=a, q=q)
    assert voices.judge(post(text), NOW).reject == "bait", text


HYPE_WORDS = ["insane", "crazy", "wild", "huge", "massive", "unbelievable", "mind-blowing", "game changer"]


# 9f12d28 / PR 15 finding 4: hype counted once per pattern, and a model name like "GPT-5" counted as detail.
@given(word=st.sampled_from(HYPE_WORDS), n=st.integers(2, 5),
       model=st.sampled_from(["GPT-5", "Llama-4", "Gemini 3", "o3", "Claude 5"]))
@example(word="insane", n=3, model="GPT-5")
def test_repeated_hype_with_only_model_names_is_hype_only(word, n, model):
    text = " ".join([f"This is {word}."] * n) + f" Everyone has to try {model} right now, seriously."
    assert voices.judge(post(text), NOW).reject == "hype_only", text


# 9f12d28 / PR 15 finding 5: lookalike domains (evilgithub.com, docs.google.com, research.memecoin.xyz) counted as primary.
@given(prefix=words, domain=st.sampled_from(voices.PRIMARY_DOMAINS))
@example(prefix="evil", domain="github.com")
def test_lookalike_domains_are_not_primary(prefix, domain):
    assert not voices.is_primary_link(f"https://{prefix}{domain}/x/y")
    assert voices.is_primary_link(f"https://{prefix}.{domain}/x/y")      # a real subdomain still counts


@given(label=words, tld=st.sampled_from(["xyz", "io", "biz", "net"]),
       prefix=st.sampled_from(["docs", "developer", "developers", "platform", "research"]))
@example(label="memecoin", tld="xyz", prefix="research")
def test_generic_docs_prefixes_are_not_primary(label, tld, prefix):
    assert not voices.is_primary_link(f"https://{prefix}.{label}.{tld}/paper")
    assert not voices.is_primary_link("https://docs.google.com/document/d/1")


FILLER = ("spent the weekend fixing gutters and the dishwasher which took six hours total "
          "and the kitchen still smells like old coffee").split()


# 9f12d28 / PR 15 finding 6: topic term "AI" matched inside "rain" (substring, not whole word).
@given(term=st.sampled_from(["AI", "GPU", "LLM", "RAG", "TPU"]), pre=words, post_=words)
@example(term="AI", pre="r", post_="n")
def test_topic_term_inside_another_word_is_off_topic(term, pre, post_):
    host = pre + term.lower() + post_
    text = " ".join(FILLER[:6] + [host] + FILLER[6:])
    assume(term.lower() not in FILLER)
    assert voices.judge(post(text), NOW, topic_terms=[term]).reject == "off_topic", text


# 9f12d28 / PR 15 finding 7: a naive created_at crashed the whole batch; naive dates are UTC.
@given(created=st.datetimes(min_value=datetime(2006, 1, 1), max_value=datetime(2026, 12, 11)))
def test_naive_account_dates_are_read_as_utc(created):
    naive = voices.judge(post(SOLID_TAIL + " Worth it for batch jobs.", x_author(created_at=created)), NOW)
    aware = voices.judge(post(SOLID_TAIL + " Worth it for batch jobs.",
                              x_author(created_at=created.replace(tzinfo=timezone.utc))), NOW)
    assert naive == aware


# 9f12d28 / PR 15 finding 8: "If you follow me on this derivation" and "Bookmark this paper:" counted as bait.
@given(lead=st.sampled_from([
    "If you follow me on this derivation, the KV cache cost is linear in sequence length",
    "If you follow me through this proof sketch, the bound tightens by a log factor",
    "Bookmark this paper: it is the clearest explanation of speculative decoding",
    "Bookmark this repo: the eval harness finally pins every seed",
]))
@example(lead="If you follow me on this derivation, the KV cache cost is linear in sequence length")
def test_anchored_bait_rules_leave_real_sentences_alone(lead):
    assert voices.judge(post(f"{lead}. {SOLID_TAIL}"), NOW).reject != "bait"


# ab630d6 / PR 23 finding 4: hyphens were literal in the topic check, but X phrase search ignores them,
# so "ACE-Music-V1" posts that say "ACE Music V1" were thrown out as off topic.
@given(parts=st.lists(st.text(alphabet="ABCDEFGHJKLMNPQRSTUVWXYZ", min_size=2, max_size=6), min_size=2, max_size=4),
       sep_term=st.sampled_from(["-", " ", "_"]), sep_text=st.sampled_from(["-", " ", "_"]))
@example(parts=["ACE", "MUSIC", "V1"], sep_term="-", sep_text=" ")
def test_topic_terms_match_across_hyphen_space_and_underscore(parts, sep_term, sep_text):
    term = sep_term.join(parts)
    text = f"Tried {sep_text.join(parts)} on our tracks this week. {SOLID_TAIL}"
    assert voices.judge(post(text), NOW, topic_terms=[term]).reject != "off_topic"


SMALL = dict(bio=None, followers=900, listed=0, following=100)


# f14ca02 / PR 26 finding 3: the breakout rescue was effectively "1,000 likes": a post with only likes
# (no replies or reposts) or an account with no audience at all got rescued.
@given(likes=st.integers(1000, 200_000), followers=st.integers(0, 5_000), listed=st.integers(0, 3),
       talk_share=st.floats(0, 0.0199))
@example(likes=1000, followers=0, listed=0, talk_share=0.0)
def test_breakout_rescue_needs_audience_and_conversation(likes, followers, listed, talk_share):
    talk = int(likes * talk_share)
    a = x_author(**{**SMALL, "followers": followers, "listed": listed})
    p = post(SOLID_TAIL, a, likes=likes, reposts=talk, replies=0)
    assert voices.breakout_reach(p) is None


@given(followers=st.integers(0, 99), likes=st.integers(1000, 200_000))
@example(followers=0, likes=5000)
def test_breakout_rescue_needs_some_audience(followers, likes):
    a = x_author(**{**SMALL, "followers": followers, "listed": 0})
    assert voices.breakout_reach(post(SOLID_TAIL, a, likes=likes, reposts=likes, replies=likes)) is None


# f14ca02 / PR 26 finding 4: rescued posts weighed as much as credible voices in the mood.
@given(likes=st.integers(2_000, 200_000), followers=st.integers(100, 3_000))
@example(likes=40_000, followers=900)
def test_rescued_posts_weigh_less_than_a_kept_voice(likes, followers):
    a = x_author(**{**SMALL, "followers": followers})
    v = voices.judge(post(SOLID_TAIL + " Worth it for batch jobs.", a, likes=likes,
                          reposts=likes // 10, replies=likes // 10), NOW)
    assume(v.keep and any(r.startswith("Breaking out") for r in v.reasons))
    assert v.credibility < voices.KEEP_SCORE
