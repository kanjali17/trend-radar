"""Importance invariants (docs/invariants.md, I1-I4), on the code as merged."""
from datetime import datetime, timedelta, timezone

from hypothesis import given, settings, strategies as st

from jobs import importance
from jobs.models import Item

T0 = datetime(2026, 12, 10, tzinfo=timezone.utc)
TITLES = ["Acme launches new model", "OpenAI releases GPT-7", "Vulnerability found in npm package",
          "Ask HN: how to learn Rust?", "Anthropic sued over copyright", "New paper on scaling laws",
          "Nvidia acquires startup for $2B"]
URLS = ["https://openai.com/index/gpt-7", "https://example.com/post", "https://github.com/acme/model",
        "https://arxiv.org/abs/2612.00001", "https://www.anthropic.com/news/x"]


@st.composite
def topic(draw):
    n = draw(st.integers(1, 6))
    items = []
    for i in range(n):
        src = draw(st.sampled_from(["hn", "reddit", "github", "arxiv", "rss"]))
        items.append(Item(source=src, external_id=str(i), url=draw(st.sampled_from(URLS)),
                          title=draw(st.sampled_from(TITLES)), score=draw(st.integers(0, 800)),
                          comments=draw(st.integers(0, 400)),
                          posted_at=T0 + timedelta(hours=draw(st.floats(0, 96)))))
    return items, draw(st.sampled_from(TITLES)), draw(st.floats(0, 100))


@settings(max_examples=500, deadline=None)
@given(topic(), st.floats(0, 200))
def test_bounded(t, after_h):
    items, name, heat = t
    v, p = importance.compute(items, name, None, heat, T0, T0 + timedelta(hours=96 + after_h))
    assert 0 <= v <= 100
    if p.must_know:
        assert v >= 75


@settings(max_examples=500, deadline=None)
@given(topic(), st.floats(0, 99), st.floats(0, 50))
def test_more_heat_never_lowers_importance(t, heat, more):
    items, name, _ = t
    now = T0 + timedelta(hours=100)
    a, _ = importance.compute(items, name, None, heat, T0, now)
    b, _ = importance.compute(items, name, None, min(100, heat + more), T0, now)
    assert b >= a - 0.1


@settings(max_examples=500, deadline=None)
@given(topic(), st.floats(0, 100), st.floats(0, 100))
def test_no_new_activity_never_raises_importance(t, h1, dh):
    items, name, heat = t
    heat = heat * 0.4
    items = [it for it in items if it.posted_at <= T0 + timedelta(hours=h1 * 1.5)] or items[:1]
    if items[0].posted_at > T0 + timedelta(hours=h1 * 1.5):
        return
    now1 = T0 + timedelta(hours=h1 * 1.5)
    a, _ = importance.compute(items, name, None, heat, T0, now1)
    b, _ = importance.compute(items, name, None, heat, T0, now1 + timedelta(hours=dh))
    assert b <= a + 0.1, (a, b)


def test_counterexample_old_item_leaving_the_window():
    """Before the fix the 36h window was anchored to now: this topic went from 26.7 to 41.0 between
    35.9h and 36.1h with no new activity, and then decayed again."""
    items = [Item(source="hn", external_id="1", url="https://news.ycombinator.com/item?id=1",
                  title="Acme launches new model", score=300, comments=150, posted_at=T0),
             Item(source="reddit", external_id="2", url="https://reddit.com/r/x/2", title="Acme model thoughts",
                  score=40, comments=10, posted_at=T0 + timedelta(hours=30))]
    values = [importance.compute(items, "Acme new model", "A new model", 40, T0, T0 + timedelta(hours=h))[0]
              for h in (30, 35.9, 36.1, 40, 60)]
    assert values == sorted(values, reverse=True), values


def test_future_dated_item_does_not_hide_recent_ones():
    now = T0 + timedelta(hours=50)
    items = [Item(source="hn", external_id="1", url="u1", title="Acme launches", posted_at=now - timedelta(hours=10)),
             Item(source="rss", external_id="2", url="u2", title="Acme launches", posted_at=now + timedelta(hours=30))]
    assert importance.burst_age_h(items, None, now) == 10.0
