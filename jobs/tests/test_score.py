from datetime import timedelta

import pytest

from jobs import score
from jobs.tests.conftest import NOW, mk


def test_normalized_engagement_is_per_source_percentile():
    items = [mk("hn", "1", "a", score=10), mk("hn", "2", "b", score=1000),
             mk("github", "x/y", "c", stars=50), mk("github", "x/z", "d", stars=5000),
             mk("arxiv", "2512.1", "e")]
    n = score.normalized_engagement(items)
    # the top HN story and the top repo are equally "hot" within their sources
    assert n[("hn", "2")] == n[("github", "x/z")] == pytest.approx(0.75)
    assert n[("hn", "1")] == n[("github", "x/y")] == pytest.approx(0.25)
    assert n[("arxiv", "2512.1")] == score.NO_SIGNAL_WEIGHT


def test_heat_formula():
    items = [mk("hn", "1", "a", hours_ago=2), mk("reddit", "r1", "b", hours_ago=3),
             mk("hn", "2", "c", hours_ago=72)]
    norm = {("hn", "1"): 0.8, ("reddit", "r1"): 0.6, ("hn", "2"): 7.0}
    h = score.topic_heat(items, norm, NOW)
    assert h.engagement_24h == pytest.approx(1.4)
    assert h.baseline_7d == pytest.approx(1.0)          # 7.0 over 7 days
    assert h.source_count == 2
    assert h.heat_raw == pytest.approx(1.4 / 1.0 * 1.25)


def test_baseline_floor_prevents_divide_by_zero():
    h = score.topic_heat([mk("hn", "1", "a")], {("hn", "1"): 1.0}, NOW)
    assert h.baseline_7d == score.BASELINE_FLOOR
    assert h.heat_raw == pytest.approx(2.0)


def test_sticky_sources_use_fetched_at():
    repo = mk("github", "a/b", "a/b", hours_ago=24 * 5)
    repo.fetched_at = NOW - timedelta(hours=1)
    h = score.topic_heat([repo], {repo.key: 1.0}, NOW)
    assert h.engagement_24h == 1.0


def test_percentile_scores():
    ref = [1.0, 2.0, 3.0, 4.0]
    out = score.percentile_scores({1: 4.0, 2: 1.0, 3: 0.0, 4: 10.0}, ref)
    assert out == {1: 100.0, 2: 25.0, 3: 0.0, 4: 100.0}


@pytest.mark.parametrize("heat,prev,expected", [
    (50, None, (0.0, "rising")),
    (60, 50, (10.0, "rising")),
    (52, 50, (2.0, "peaking")),
    (40, 50, (-10.0, "fading")),
    (45, 50, (-5.0, "peaking")),
])
def test_velocity_and_status(heat, prev, expected):
    assert score.velocity_and_status(heat, prev) == expected
