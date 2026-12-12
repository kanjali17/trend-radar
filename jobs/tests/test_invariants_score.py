"""Scoring invariants (docs/invariants.md, S1-S6).

Z3 proves properties of the formulas over all reals. The refinement tests below then check that the
real jobs/score.py computes exactly those formulas (same gravity, bonus, penalty, denominator and 6h
scaling), and Hypothesis checks the monotonicity claims on the real code too. So a change to score.py
either keeps the proved formula or fails here."""
import math
from datetime import datetime, timedelta, timezone

import z3
from hypothesis import assume, given, settings, strategies as st

from jobs import score
from jobs.models import Item

NOW = datetime(2026, 12, 12, 12, tzinfo=timezone.utc)


def prove(claim, *assumptions):
    s = z3.Solver()
    s.add(*assumptions)
    s.add(z3.Not(claim))
    r = s.check()
    assert r == z3.unsat, f"counterexample: {s.model()}" if r == z3.sat else r


# ---------------------------------------------------------------- Z3 proofs

def Max(*xs):
    m = xs[0]
    for x in xs[1:]:
        m = z3.If(x > m, x, m)
    return m


def test_z3_breakout_ratio_bounded_and_monotone():
    """S5: denominator >= floor > 0, so the ratio is defined and >= 0; more engagement never lowers it,
    a bigger audience or a higher usual median never raises it."""
    e, e2, f, f2, m, m2, floor = z3.Reals("e e2 f f2 m m2 floor")
    ratio = lambda e, f, m: e / Max(f * 0.01, m, floor)
    base = [e >= 0, e2 >= e, f >= 0, f2 >= f, m >= 0, m2 >= m, floor > 0]
    prove(Max(f * 0.01, m, floor) >= floor, *base)
    prove(ratio(e, f, m) >= 0, *base)
    prove(ratio(e2, f, m) >= ratio(e, f, m), *base)
    prove(ratio(e, f2, m) <= ratio(e, f, m), *base)
    prove(ratio(e, f, m2) <= ratio(e, f, m), *base)
    prove(ratio(e, f, m) <= e / floor, *base)


def test_z3_first_6h_estimate():
    """S6: the 6h estimate is never above the total and grows with the total (continuity at 6h is
    checked on the code below)."""
    t, t2, age = z3.Reals("t t2 age")
    est = lambda t, a: z3.If(a <= 6, t, t * 6 / a)
    base = [t >= 0, t2 >= t, age >= 0.25]
    prove(est(t, age) <= t, *base)
    prove(est(t, age) >= 0, *base)
    prove(est(t2, age) >= est(t, age), *base)


def test_z3_heat_raw_signs_and_monotonicity():
    """S3: heat_raw >= 0; up with 24h engagement and source families, down with the 7-day baseline and age.
    (age + 2) ** 0.3 is modelled as any positive, non-decreasing function of age."""
    e, e2, prev, prev2, n, n2, a, a2, floor = z3.Reals("e e2 prev prev2 n n2 a a2 floor")
    pen = z3.Real("pen")
    D = z3.Function("decay", z3.RealSort(), z3.RealSort())
    x, y = z3.Reals("x y")
    axioms = [z3.ForAll([x], z3.Implies(x >= 0, D(x) >= 2 ** 0.3 - 0.01)),
              z3.ForAll([x, y], z3.Implies(z3.And(0 <= x, x <= y), D(x) <= D(y)))]
    heat = lambda e, prev, n, a: (e / Max(prev / 7, floor)) * (1 + 0.25 * (n - 1)) * pen / D(a)
    base = axioms + [e >= 0, e2 >= e, prev >= 0, prev2 >= prev, n >= 1, n2 >= n, a >= 0, a2 >= a,
                     floor == score.BASELINE_FLOOR, z3.Or(pen == 1, pen == score.PAPER_ONLY_PENALTY)]
    prove(heat(e, prev, n, a) >= 0, *base)
    prove(heat(e2, prev, n, a) >= heat(e, prev, n, a), *base)
    prove(heat(e, prev2, n, a) <= heat(e, prev, n, a), *base)
    prove(heat(e, prev, n2, a) >= heat(e, prev, n, a), *base)
    prove(heat(e, prev, n, a2) <= heat(e, prev, n, a), *base)


# ---------------------------------------------------------------- the code, against the same claims

def it(kind, n, hours_ago=1, **kw):
    src = {"hf_model": "hf", "hf_paper": "hf"}.get(kind, kind)
    item = Item(source=src, external_id=f"{kind}{n}", url=f"https://e.com/{kind}/{n}", title="t",
                posted_at=NOW - timedelta(hours=hours_ago), **kw)
    if kind in ("hf_model", "hf_paper"):
        item.external_id = ("paper:" if kind == "hf_paper" else "") + item.external_id
    assume(item.kind == kind)
    return item


eng = st.integers(0, 5000)
KINDS = ["hn", "reddit", "github", "arxiv", "hf_model", "hf_paper"]
items_st = st.lists(st.tuples(st.sampled_from(KINDS), eng, st.floats(0, 200)), min_size=1, max_size=12)


def build(spec):
    out = []
    for n, (kind, v, h) in enumerate(spec):
        kw = {"github": {"stars": v}, "arxiv": {}, "hf_paper": {"likes": v}}.get(kind, {"score": v})
        item = it(kind, n, hours_ago=h, **kw)
        item.fetched_at = NOW - timedelta(hours=h / 2)       # sticky kinds (github, hf_model) use this
        out.append(item)
    return out


def model_heat(e24, baseline, families, paper_only, age):
    """The exact formula the Z3 proof is about."""
    pen = score.PAPER_ONLY_PENALTY if paper_only else 1.0
    return (e24 / baseline) * (1 + 0.25 * (families - 1)) * pen / (age + 2) ** 0.3


@settings(max_examples=300, deadline=None)
@given(items_st)
def test_normalized_engagement_in_unit_interval_and_monotone(spec):
    """S1: within a kind, percentile is in (0, 1] and never lower for more engagement."""
    items = build(spec)
    norm = score.normalized_engagement(items)
    for a in items:
        assert 0 < norm[a.key] <= 1
        for b in items:
            ra, rb = score.raw_engagement(a), score.raw_engagement(b)
            if a.kind == b.kind and ra is not None and ra <= rb:
                assert norm[a.key] <= norm[b.key]


@settings(max_examples=300, deadline=None)
@given(items_st)
def test_topic_heat_nonnegative_and_finite(spec):
    items = build(spec)
    h = score.topic_heat(items, score.normalized_engagement(items), NOW)
    assert h.heat_raw >= 0 and h.heat_raw < float("inf") and h.baseline_7d >= score.BASELINE_FLOOR


@settings(max_examples=300, deadline=None)
@given(items_st)
def test_refinement_topic_heat_is_the_proved_formula(spec):
    """The code computes the formula Z3 reasons about: same bonus, penalty, gravity and baseline floor."""
    items = build(spec)
    norm = score.normalized_engagement(items)
    h = score.topic_heat(items, norm, NOW)
    paper_only = {score.source_family(i) for i in items} == {"papers"}
    assert h.baseline_7d == max(h.baseline_7d, score.BASELINE_FLOOR)
    assert math.isclose(h.heat_raw, model_heat(h.engagement_24h, h.baseline_7d, h.families, paper_only, h.age_hours),
                        rel_tol=1e-9, abs_tol=1e-12)
    assert score.GRAVITY == 0.3


@settings(max_examples=300, deadline=None)
@given(items_st, st.floats(0, 23), st.floats(0.1, 30))
def test_heat_on_the_code_falls_with_age_and_rises_with_a_new_family(spec, h0, dt):
    """S3 on the real code: the same recent items, seen later, never score higher; another source
    family joining with fresh activity never lowers heat."""
    items = [i for i in build(spec) if i.kind not in score.STICKY_KINDS]
    if not items:
        return
    for i in items:                                     # all inside the last 24h at both times
        i.posted_at = NOW - timedelta(hours=h0 * (int(i.external_id[-1:] or 0) % 3 + 1) / 3)
    norm = score.normalized_engagement(items)
    a = score.topic_heat(items, norm, NOW).heat_raw
    later = score.topic_heat(items, norm, NOW + timedelta(minutes=dt)).heat_raw
    assert later <= a + 1e-12
    extra = Item(source="rss", external_id="new-family", url="https://e.com/x", title="t", posted_at=NOW)
    if any(i.source == "rss" for i in items):
        return
    norm2 = dict(norm)
    norm2[extra.key] = score.NO_SIGNAL_WEIGHT
    assert score.topic_heat(items + [extra], norm2, NOW).heat_raw >= a - 1e-12


@given(st.dictionaries(st.integers(0, 30), st.floats(-5, 1e6, allow_nan=False), min_size=1))
def test_percentile_scores_bounded_and_monotone(raw):
    """S2: heat is in [0, 100], 0 for non-positive raw, and order-preserving."""
    ref = [v for v in raw.values() if v > 0]
    out = score.percentile_scores(raw, ref)
    for k, v in raw.items():
        assert 0 <= out[k] <= 100
        if v <= 0:
            assert out[k] == 0
        for k2, v2 in raw.items():
            if v <= v2:
                assert out[k] <= out[k2]
    if ref:
        assert max(out.values()) == 100


@given(st.floats(0, 100), st.one_of(st.none(), st.floats(0, 100)))
def test_velocity_and_status_agree(heat, prev):
    """S4: the status always matches the (rounded) velocity that is shown next to it."""
    v, status = score.velocity_and_status(heat, prev)
    assert status == ("rising" if v > 5 else "fading" if v < -5 else "peaking")


@given(eng, st.one_of(st.none(), st.integers(0, 10**8)), st.one_of(st.none(), st.floats(0, 1e5)),
       st.floats(0, 72), st.integers(0, 10**6), st.floats(0, 1e4))
def test_breakout_ratio_code_matches_proof(total, followers, median, age_h, more_f, more_m):
    """S5 and S6 on the real code: it computes the proved formulas, and the monotonicity holds."""
    item = Item(source="x", external_id="1", url="u", likes=total, posted_at=NOW - timedelta(hours=age_h))
    e6 = score.engagement_first_6h(item, NOW)
    age = max(age_h, 0.25)
    assert math.isclose(e6, total if age <= 6 else total * 6 / age, rel_tol=1e-9)        # refinement, S6
    assert 0 <= e6 <= total
    r = score.breakout_ratio(e6, followers, median)
    assert math.isclose(r, e6 / max((followers or 0) * 0.01, median or 0.0, score.BREAKOUT_FLOOR), rel_tol=1e-9)
    assert 0 <= r <= e6 / score.BREAKOUT_FLOOR + 1e-9
    assert score.breakout_ratio(e6 + 1, followers, median) >= r
    assert score.breakout_ratio(e6, (followers or 0) + more_f, median) <= r + 1e-12
    assert score.breakout_ratio(e6, followers, (median or 0) + more_m) <= r + 1e-12


@given(eng, st.floats(5.0, 6.0), st.floats(6.0, 7.0))
def test_first_6h_estimate_is_continuous_at_six_hours(total, a, b):
    """S6: no jump at the 6h boundary: estimates just before and after 6h differ by at most the slope."""
    def est(h):
        return score.engagement_first_6h(
            Item(source="x", external_id="1", url="u", likes=total, posted_at=NOW - timedelta(hours=h)), NOW)
    assert abs(est(a) - est(b)) <= total * (b - a) / 6 + 1e-6
