from datetime import datetime, timedelta, timezone

from jobs import voices
from jobs.voices import Author, Post

NOW = datetime(2026, 12, 12, tzinfo=timezone.utc)
OLD = NOW - timedelta(days=5 * 365)


def x_author(**kw):
    base = dict(source="x", handle="someone", bio="ML engineer at a robotics startup", followers=4_000,
                following=600, listed=40, created_at=OLD)
    return Author(**{**base, **kw})


def post(text, author=None, links=(), **kw):
    return Post(source="x", external_id=kw.pop("id", "1"), url="https://x.com/a/status/1", text=text,
                author=author or x_author(), links=list(links), **kw)


SOLID = ("Ran the new 8B model on our eval set: 71% vs 64% for last month's release, "
         "but latency doubled on long contexts. Worth it for batch jobs, not for chat.")


def test_practitioner_with_specifics_is_kept():
    v = voices.judge(post(SOLID), NOW)
    assert v.keep and v.tier == "practitioner" and v.role == "Engineer"


def test_engagement_bait_is_dropped_even_from_big_accounts():
    big = x_author(followers=900_000, listed=8_000, bio="AI researcher")
    for text in ["Like + follow for more AI tips. This new model is great and you need to try it today.",
                 "Comment 'AGENT' and I'll DM you the full guide to building agents with the new SDK.",
                 "Nobody is talking about this new release, and it is going to change how we all write code."]:
        assert voices.judge(post(text, big), NOW).reject == "bait", text


def test_spam_and_crypto_promo_are_dropped():
    assert voices.judge(post("Free mint for our AI agent token, airdrop live now, link in bio"), NOW).reject == "spam"
    assert voices.judge(post("AI picks this week $NVDA $AMD $SMCI $PLTR all going up, here is why I like them"), NOW).reject == "promo"
    assert voices.judge(post(SOLID + " #ai #ml #llm #agents #genai"), NOW).reject == "spam"


def test_new_and_follow_farming_accounts_are_dropped():
    assert voices.judge(post(SOLID, x_author(created_at=NOW - timedelta(days=20))), NOW).reject == "new_account"
    farmer = x_author(bio="AI enthusiast | tips daily", followers=900, following=7_000, listed=0)
    assert voices.judge(post(SOLID, farmer), NOW).reject == "low_credibility"


def test_popularity_alone_is_not_credibility():
    celeb = x_author(bio="Living my best life", followers=40_000, listed=10, following=100)
    assert voices.judge(post(SOLID, celeb), NOW).reject == "low_credibility"


def test_primary_source_link_lifts_a_mid_account():
    mid = x_author(bio="Grad student", followers=800, listed=2)
    assert not voices.judge(post(SOLID, mid), NOW).keep
    v = voices.judge(post(SOLID, mid, links=["https://arxiv.org/abs/2612.01234"]), NOW)
    assert v.keep and v.sourced and "Links a primary source" in v.reasons


def test_hype_without_detail_is_dropped_but_hype_with_numbers_is_kept():
    hype = "This is insane. Game changer for everyone building with AI agents, you have to see it 🤯"
    assert voices.judge(post(hype), NOW).reject == "hype_only"
    assert voices.judge(post("Insane result: 92% on SWE-bench Verified, up from 78%. Game changer for code review."), NOW).keep


def test_known_lab_accounts_skip_account_checks():
    lab = Author(source="x", handle="AnthropicAI", followers=10, created_at=NOW - timedelta(days=1))
    v = voices.judge(post("Short note.", lab, links=["https://docs.anthropic.com/en/release-notes"]), NOW)
    assert v.keep and v.tier == "known" and v.role == "AI lab"


def test_hn_comment_uses_karma():
    hn = Author(source="hn", handle="pg2", karma=12_000, created_at=OLD, bio="")
    low = Author(source="hn", handle="newbie", karma=15, created_at=OLD)
    assert voices.judge(Post("hn", "1", "u", SOLID, hn), NOW).keep
    assert voices.judge(Post("hn", "2", "u", SOLID, low), NOW).reject == "low_credibility"


def test_off_topic_and_short_posts():
    assert voices.judge(post("Totally agree with this take, well said."), NOW).reject == "too_short"
    assert voices.judge(post(SOLID), NOW, topic_terms=["Gemini"]).reject == "off_topic"
    assert voices.judge(post(SOLID), NOW, topic_terms=["8B model"]).keep


def test_screen_counts_receipt_and_collapses_duplicates():
    posts = [post(SOLID, id="1"), post(SOLID + " https://t.co/x", x_author(handle="b", followers=60_000, listed=400), id="2"),
             post("Like + follow for more", id="3"), post("airdrop now", id="4")]
    kept, receipt = voices.screen(posts, NOW)
    assert len(kept) == 1 and kept[0][0].external_id == "2"     # the more credible copy wins
    assert receipt["duplicate"] == 1 and receipt["bait"] == 1 and receipt["spam"] == 1
    assert sum(receipt.values()) + len(kept) == len(posts)


def test_primary_link_detection():
    assert voices.is_primary_link("https://www.github.com/org/repo")
    assert voices.is_primary_link("https://docs.example.com/guide")
    assert not voices.is_primary_link("https://medium.com/@x/my-take")
