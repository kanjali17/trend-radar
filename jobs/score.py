"""Heat score, velocity and status (spec section 5, "Heat score")."""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from datetime import datetime, timedelta

from . import links
from .config import CREATOR_FEEDS
from .models import Item

BASELINE_FLOOR = 0.5          # min mean-daily engagement, avoids divide-by-zero
NO_SIGNAL_WEIGHT = 0.3        # arXiv has no engagement numbers; count each paper as this
STATUS_BAND = 5.0
# GitHub repos and HF models stay on their trending lists for days; they count as
# active while we keep seeing them, so their activity time is fetched_at.
STICKY_KINDS = {"github", "hf_model"}
# arXiv and HF daily papers list the same papers, so together they are one source family
# for the multi-source bonus, and a topic seen only there gets PAPER_ONLY_PENALTY.
# Visibility (Topic.source_count >= 2) counts families too: a paper's arXiv and HF Papers listings are
# the same paper, not two independent sources (golden-set eval, docs/importance.md).
PAPER_KINDS = {"arxiv", "hf_paper"}
PAPER_ONLY_PENALTY = 0.6
# HN-style time decay on topic age: heat_raw / (age_hours + 2) ** GRAVITY.
GRAVITY = 0.3


def raw_engagement(item: Item) -> float | None:
    k = item.kind
    if k in ("hn", "reddit"):
        return float((item.score or 0) + (item.comments or 0))
    if k == "github":
        return float(item.stars or 0)
    if k == "hf_model":
        return float(item.score or item.likes or 0)
    if k == "hf_paper":
        return float((item.likes or 0) + (item.comments or 0))
    return None


def normalized_engagement(items: list[Item]) -> dict[tuple[str, str], float]:
    """Percentile of each item's engagement within its own kind, in (0, 1]."""
    by_kind: dict[str, list[float]] = {}
    for it in items:
        v = raw_engagement(it)
        if v is not None:
            by_kind.setdefault(it.kind, []).append(v)
    for vals in by_kind.values():
        vals.sort()
    out: dict[tuple[str, str], float] = {}
    for it in items:
        v = raw_engagement(it)
        if v is None:
            out[it.key] = NO_SIGNAL_WEIGHT
            continue
        vals = by_kind[it.kind]
        # mid-rank percentile handles ties fairly
        lo, hi = bisect_left(vals, v), bisect_right(vals, v)
        out[it.key] = ((lo + hi) / 2) / len(vals) if len(vals) > 1 else 1.0
        out[it.key] = max(out[it.key], 1.0 / (2 * len(vals)))
    return out


def activity_time(item: Item) -> datetime | None:
    if item.kind in STICKY_KINDS:
        return item.fetched_at or item.posted_at
    return item.posted_at or item.fetched_at


def source_family(item: Item) -> str:
    """Independent reporting counts once per publisher: arXiv and HF Papers listing the same paper are
    one family, but The Verge and CNBC reporting the same story are two (an outlet is the article's
    host), and so are two HN threads on articles from two different sites. Company posts (rss) stay one family whatever the feed."""
    if item.kind in PAPER_KINDS:
        return "papers"
    if item.source in ("x", "bsky"):
        return "social"            # posts on any network are one source: chatter alone never shows a topic
    if item.source == "news":
        outlet = _outlet_host(item)   # a Techmeme entry counts as the outlet it links, creators included
        return "social" if outlet in CREATOR_HOSTS else f"news:{outlet}"
    if item.source == "hn":
        return f"hn:{_hn_linked_host(item)}"
    return item.source


CREATOR_HOSTS = {links.host(url) for _, url in CREATOR_FEEDS}   # creators' own blogs: commentary, like their posts


def _hn_linked_host(item: Item) -> str:
    """The publisher an HN link post discusses; text posts (Ask/Show HN) share one family."""
    first = (item.body or "").split("\n", 1)[0].strip()
    return links.host(first) if first.startswith("http") else "self"


# Techmeme entries point at someone else's article; they count as that article's outlet.
# (A Lobsters item's link already is the external article.)
AGGREGATOR_HOSTS = {"techmeme.com"}


def _outlet_host(item: Item) -> str:
    own = links.host(item.url)
    if own in AGGREGATOR_HOSTS:
        linked = links.first_external_link(item)
        return links.host(linked) if linked else own
    return own


def source_families(items: list[Item]) -> int:
    """Independent sources for the two-source rule (Topic.source_count)."""
    return len(families(items))


# An HN thread below this (points and comments) is a repost nobody engaged with: it can make a topic
# have an HN source, but not a second one (the same floor as importance.LOW_ENGAGEMENT).
HN_INDEPENDENT_POINTS, HN_INDEPENDENT_COMMENTS = 50, 20


def families(items: list[Item]) -> set[str]:
    fams, minor_hn = set(), False
    for it in items:
        if (it.source == "hn" and (it.score or 0) < HN_INDEPENDENT_POINTS
                and (it.comments or 0) < HN_INDEPENDENT_COMMENTS):
            minor_hn = True
            continue
        fams.add(source_family(it))
    if minor_hn and not any(f.startswith("hn:") for f in fams):
        fams.add("hn:")
    return fams


@dataclass
class TopicHeat:
    engagement_24h: float
    baseline_7d: float
    families: int
    age_hours: float
    heat_raw: float


def topic_heat(items: list[Item], norm: dict[tuple[str, str], float], now: datetime) -> TopicHeat:
    """Age is measured from the earliest post among `items` (clipped to the 8-day window),
    so a story that returns after a quiet spell scores as fresh again."""
    day_ago, week_start = now - timedelta(hours=24), now - timedelta(days=8)
    e24 = prev = 0.0
    for it in items:
        t = activity_time(it)
        if t is None:
            continue
        w = norm.get(it.key, 0.0)
        if t >= day_ago:
            e24 += w
        elif t >= week_start:
            prev += w
    baseline = max(prev / 7.0, BASELINE_FLOOR)
    fams = families(items)
    heat_raw = (e24 / baseline) * (1 + 0.25 * (len(fams) - 1))
    if fams == {"papers"}:
        heat_raw *= PAPER_ONLY_PENALTY
    start = min((t for it in items if (t := activity_time(it))), default=now)
    age_h = max((now - max(start, week_start)).total_seconds() / 3600, 0.0)
    heat_raw /= (age_h + 2) ** GRAVITY
    return TopicHeat(e24, baseline, len(fams), age_h, heat_raw)


def percentile_scores(raw: dict[int, float], reference: list[float]) -> dict[int, float]:
    """Map raw heat to 0-100 by percentile rank against `reference` (active visible topics)."""
    ref = sorted(reference)
    out = {}
    for tid, v in raw.items():
        if v <= 0 or not ref:
            out[tid] = 0.0
            continue
        rank = bisect_right(ref, v)
        out[tid] = round(100.0 * rank / len(ref), 1)
    return out


def velocity_and_status(heat: float, previous: float | None) -> tuple[float, str]:
    """A brand-new topic has no snapshot yet, so its previous heat counts as 0."""
    velocity = round(heat - (previous or 0.0), 1)
    if velocity > STATUS_BAND:
        return velocity, "rising"
    if velocity < -STATUS_BAND:
        return velocity, "fading"
    return velocity, "peaking"


# ---------------------------------------------------------------- breakouts

BREAKOUT_FLOOR = 50.0          # min denominator: tiny accounts can't get infinite ratios
FIRST_HOURS = 6.0


def engagement_total(item: Item) -> float:
    # likes/reposts/replies for X and Bluesky; points + comments for HN (score)
    return float((item.likes or 0) + (item.reposts or 0) + (item.comments or 0) + (item.score or 0))


def engagement_first_6h(item: Item, now: datetime) -> float:
    """We only see current totals. Posts younger than 6h count in full; older posts are
    scaled linearly to their first 6 hours (a conservative estimate, since early hours are hottest)."""
    total = engagement_total(item)
    if not item.posted_at:
        return total
    age_h = max((now - item.posted_at).total_seconds() / 3600, 0.25)
    return total if age_h <= FIRST_HOURS else total * FIRST_HOURS / age_h


def breakout_ratio(eng_6h: float, followers: int | None, author_median: float | None,
                   floor: float = BREAKOUT_FLOOR) -> float:
    """engagement_in_first_6h / max(author_followers × 0.01, author_median_engagement, floor)."""
    denom = max((followers or 0) * 0.01, author_median or 0.0, floor)
    return eng_6h / denom
