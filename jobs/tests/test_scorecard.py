from jobs.scorecard import Signals, breakout_outcome, evidence, topic_outcome


def test_topic_outcomes():
    assert topic_outcome(Signals(recent_items=3)) == "stuck"
    assert topic_outcome(Signals(hn_hits=2)) == "stuck"
    assert topic_outcome(Signals(stars_then=1000, stars_now=2500)) == "stuck"
    assert topic_outcome(Signals(stars_then=100, stars_now=200)) == "too_early"   # +100 stars is too small
    assert topic_outcome(Signals()) == "faded"
    assert topic_outcome(Signals(recent_items=1)) == "too_early"


def test_breakout_outcomes():
    assert breakout_outcome("checks_out", "stuck") == "held"
    assert breakout_outcome("checks_out", "faded") == "overstated"
    assert breakout_outcome("false", "faded") == "held"
    assert breakout_outcome("overstated", "stuck") == "overstated"
    assert breakout_outcome("overstated", None) == "held"
    assert breakout_outcome("unverified", "stuck") == "too_early"
    assert breakout_outcome("checks_out", None) == "too_early"


def test_evidence_text():
    text, url = evidence(Signals(recent_items=1, hn_hits=2, stars_then=900, stars_now=4100,
                                 repo_url="https://github.com/a/b"))
    assert text == "1 new item from our sources this week; 2 HN threads this week; GitHub stars 900 → 4,100"
    assert url == "https://github.com/a/b"
    assert evidence(Signals())[0] == "no new discussion this week"
