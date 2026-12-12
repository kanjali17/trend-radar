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
    assert voices.is_primary_link("https://docs.anthropic.com/en/docs/intro")
    assert not voices.is_primary_link("https://medium.com/@x/my-take")


# Regressions found in review (PR 15).

def test_link_posts_about_different_papers_are_not_duplicates():
    posts = [post("https://arxiv.org/abs/2612.00001", id="1", links=["https://arxiv.org/abs/2612.00001"]),
             post("https://github.com/foo/bar", id="2", links=["https://github.com/foo/bar"]),
             post("New paper out today on sparse attention for long video, short summary below",
                  id="3", links=["https://arxiv.org/abs/2612.00003"]),
             post("New paper out today on sparse attention for long video, short summary below",
                  id="4", links=["https://arxiv.org/abs/2612.00004"])]
    kept, receipt = voices.screen(posts, NOW)
    assert receipt["duplicate"] == 0 and len(kept) == 4


def test_ordinary_tech_phrasing_is_not_spam_or_bait():
    for text in [
        "Claude can now use code execution in the API, so the agent runs its own tests before replying.",
        "Hiring research engineers for our inference team. DM me if you have shipped CUDA kernels before.",
        "With the new scheduler the cluster can pump through twice the jobs at the same 40ms p99 latency.",
        "If you follow me on this derivation, the KV cache cost is linear in sequence length, not quadratic.",
        "Bookmark this paper: it is the clearest explanation of speculative decoding I have read this year.",
    ]:
        assert voices.judge(post(text), NOW).keep, text


def test_curly_quotes_and_contractions_still_count_as_bait():
    for text in ["Comment “AGENT” and I’ll DM you the full guide to shipping agents in production.",
                 "Reply with your email and I'll DM you the full guide to shipping agents in production.",
                 "You’re not ready for what this new agent framework does to your whole dev workflow.",
                 "Nobody's talking about this new release and it will change how every team writes code."]:
        assert voices.judge(post(text), NOW).reject == "bait", text


def test_stacked_hype_words_and_model_names_are_not_detail():
    assert voices.judge(post("This is INSANE. Absolutely mind-blowing. Game changer. Crazy wild huge. Try it now!!"),
                        NOW).reject == "hype_only"
    assert voices.judge(post("🤯🤯 AGI is achieved. It's over. Everything changes with GPT-5, you have to see it"),
                        NOW).reject == "hype_only"


def test_lookalike_domains_are_not_primary_sources():
    for url in ["https://evilgithub.com/x", "https://notarxiv.org/abs/1", "https://docs.google.com/document/d/1",
                "https://research.memecoin.xyz/paper"]:
        assert not voices.is_primary_link(url), url
    assert voices.is_primary_link("https://gist.github.com/x/1")


def test_topic_terms_match_whole_words():
    text = "Spent the weekend fixing rain gutters and the again-broken dishwasher, which took 6 hours total."
    assert voices.judge(post(text), NOW, topic_terms=["AI"]).reject == "off_topic"


def test_naive_account_dates_are_treated_as_utc():
    assert voices.judge(post(SOLID, x_author(created_at=datetime(2020, 1, 1))), NOW).keep


def test_mentions_ignores_phrase_punctuation():
    from jobs.voices import _mentions
    assert _mentions("ACE-Music-V1-Flash", "trying ACE Music V1 Flash today")
    assert _mentions("GPT-6.3", "gpt 6.3 is out")
    assert _mentions("GPT 6.3", "GPT-6.3 is out")
    assert not _mentions("GPT-6.3", "GPT-6.35 is out")
    assert _mentions("DeepSeek’s V4", "DeepSeek's V4 weights")
    assert not _mentions("", "anything")


def test_small_creator_breaking_out_is_kept():
    # anjali's example: a small account's math post that travels far beyond its audience.
    small = x_author(handle="smallmath", bio="math student", followers=900, listed=2)
    text = ("I think I found a counterexample to the conjecture from last week's paper: the bound fails "
            "for n = 17, worked through the full construction in the thread below.")
    assert voices.judge(post(text, small), NOW).reject == "low_credibility"          # ordinary day: not enough
    v = voices.judge(post(text, small, likes=38_000, reposts=4_000, replies=900), NOW)
    assert v.keep and v.reasons[0].startswith("Breaking out:") and v.credibility == voices.BREAKOUT_WEIGHT


def test_breakout_does_not_rescue_bait_spam_or_new_accounts():
    small = x_author(handle="smallmath", bio="", followers=900, listed=0)
    assert voices.judge(post("Like + follow for more AI tips. This new model is great and you need to try it today.",
                             small, likes=50_000), NOW).reject == "bait"
    fresh = x_author(followers=200, listed=0, bio="", created_at=NOW - timedelta(days=10))
    assert voices.judge(post(SOLID, fresh, likes=50_000), NOW).reject == "new_account"
    # Big accounts with ordinary engagement are not "breaking out".
    assert voices.breakout_reach(post(SOLID, x_author(followers=2_000_000), likes=5_000, replies=500)) is None
    # Bought likes: no replies or reposts to go with them.
    assert voices.breakout_reach(post(SOLID, x_author(followers=900), likes=20_000)) is None
    # No audience at all (0 followers, no lists): not a creator breaking out.
    assert voices.breakout_reach(post(SOLID, x_author(followers=0, listed=0), likes=20_000, replies=900)) is None
