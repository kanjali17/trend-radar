"""Importance: is this news a builder would be worse off not knowing? (docs/importance.md)

Heat measures reaction: how much louder a topic is today than its own last week. Importance adds who
it comes from, what kind of event it is, how many independent sources and credible people carry it,
and whether there is a primary source. The feed ranks by importance; heat is one input (attention).

    base       = 0.20 corroboration + 0.20 discussion + 0.15 actor + 0.15 event + 0.20 attention + 0.10 substance
    importance = 100 x base x freshness(event type, age), then the must-know floor

Pure functions, no I/O, so every weight is unit-tested and can be backtested on stored days.
"""
from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta

from . import actors, links, score
from .models import Item

WEIGHTS = {"corroboration": 0.20, "discussion": 0.20, "actor": 0.15, "event": 0.15, "attention": 0.20,
           "substance": 0.10}

# Event types, checked in this order on the topic name, one-liner and item titles. Drama involving
# major companies or people is real industry news (anjali: "the Jensen Huang drama would be relevant"),
# so it weighs close to research; it just fades faster. Low-signal drama stays low through the other
# components (no major actor, few sources, thin discussion).
EVENT_WEIGHT = {"launch": 1.0, "security": 0.9, "product_change": 0.85, "policy": 0.8, "drama": 0.7,
                "research": 0.7, "open_source": 0.7, "funding": 0.7, "news": 0.5}
HALF_LIFE_H = {"drama": 24, "news": 24, "launch": 48, "open_source": 48, "product_change": 48, "research": 72,
               "funding": 72, "policy": 96, "security": 96}
FRESHNESS_FLOOR = 0.25
BURST_H = 36                   # age counts from the start of the current burst, not the topic's first day

# The rule whose match comes first in the headline wins ("OpenAI launches X; critics push back" is a
# launch, "Critics push back on OpenAI's X launch" is drama); ties go to the earlier rule in this list.
_RULES: list[tuple[str, re.Pattern]] = [(k, re.compile(p, re.I)) for k, p in [
    ("security", r"\b(vulnerabilit\w*|vulnerable|CVE-\d+|exploits?\b|exploited|breach(ed|es)?|outages?|went down|"
                 r"was hacked|hacked\b|hackers? (stole|breached|accessed|leaked)|leak(ed|s)? .{0,25}(data|keys|credentials|tokens|passwords)|"
                 r"malware|zero-day|jailbreak\w*|prompt injection|supply[- ]chain attack|backdoor\w*|ransomware)"),
    ("policy", r"\b(lawsuits?|sues|sued|suing|court rul\w*|judge (rules|orders|blocks)|ruling|regulat(ion|ors?|es)|antitrust|"
               r"FTC|DOJ|(?-i:SEC)\b|Securities and Exchange|EU AI Act|AI Act|Congress|Senate|signs? (a |the )?bill|"
               r"executive order|banned|bans (AI|the|use)|tariffs?|export controls?|copyright (suit|case|ruling|claims?))"),
    ("product_change", r"\b(kills|shuts? down|shutting down|sunsets?|sunsetting|discontinu\w*|deprecat\w*|"
                       r"price (increase|hike)s?|raises (API )?prices|ends free tier|removes free)"),
    ("drama", r"\b(fired|fires (CEO|back)|ousted|resigns?|resigned|resignation|steps? down|quits?|feud\w*|controvers\w*|"
              r"backlash|accus\w*|slams?|apologi[sz]\w*|scandal|rift|walk(s|ed)? out|poach\w*|exits?|departs?|"
              r"leaves (OpenAI|Google|Meta|Anthropic|Apple|Microsoft|xAI|Nvidia|DeepMind)|joins (OpenAI|Google|Meta|Anthropic|"
              r"Apple|Microsoft|xAI|Nvidia|DeepMind)|under fire|critici[sz]\w*|blasts (\w+ )?(CEO|critics|report|claims)|spat|"
              r"drama|push(es|ed)? back|fires back|outrage|firestorm|clash(es|ed)?|layoffs?|lays? off|job cuts|whistleblow\w*)"),
    ("funding", r"(\braise[sd]? \$|\braised \$|\bfunding round|\bfunding\b|\bvaluation\b|\bvalued at\b|\bSeries [A-F]\b|"
                r"\bseed round\b|\bacqui(res|red|sition)\b|\bbuys \w+ for\b|\bmerger\b|\bIPO\b|\bgoes public\b)"),
    ("launch", r"\b(launch(es|ed|ing)?|releas(es|ed|ing)|introduc(es|ed|ing) (?!to\b)|unveil\w*|announc(es|ed|ing)|"
               r"now available|generally available|(?-i:GA)\b|ships|shipped|rolls? out|rolling out|debuts?|is out|drops|"
               r"open-sources?|open-weights?|now on Hugging Face|available (today|now|in)|new (model|version|API|feature)|"
               r"tops? (the )?leaderboard|price cuts?|cuts prices)"),
    ("research", r"\b(paper|preprint|arXiv|we (find|show|propose)|researchers (find|show)|benchmark\w*|theorem|conjecture|"
                 r"proves?|proof of (the|a) |new results?|study (finds|shows))"),
]]
# Not yet real: a launch that is only rumoured or planned is never must-know.
_SPECULATIVE = re.compile(r"\b(rumou?rs?|reportedly|reports? (say|claim)|plans? to|planning to|will (launch|release)|"
                          r"to (launch|release)|is said to|leak(ed|s)? (roadmap|plans?)|could|might|expected to)\b", re.I)
_BILLION = re.compile(r"\$\s?\d+(\.\d+)?\s?(B|bn|billion|T|trillion)\b", re.I)
PAPER_KINDS = {"arxiv", "hf_paper"}
LOW_ENGAGEMENT = {"hn": 20, "reddit": 50}      # a repost below this (points) doesn't count as independent
CODE_KINDS = {"github", "hf_model"}
PRIMARY_KINDS = PAPER_KINDS | CODE_KINDS


@dataclass
class Parts:
    corroboration: float
    discussion: float
    actor: float
    event: float
    attention: float
    substance: float
    freshness: float
    event_type: str
    first_party: str | None
    about: str | None
    families: int
    must_know: bool = False

    def as_json(self) -> dict:
        return {k: (round(v, 3) if isinstance(v, float) else v) for k, v in asdict(self).items()}


def event_type(text: str, kinds: set[str], first_party: bool = False) -> str:
    """Kind of event from a headline. The earliest matching rule wins; a company's own post that says
    it launched something is a launch even if the same headline mentions pricing or criticism."""
    hits = []
    for order, (name, rx) in enumerate(_RULES):
        m = rx.search(text)
        if m:
            hits.append((m.start(), order, name))
    names = {h[2] for h in hits}
    if first_party and "launch" in names and "security" not in names:
        return "launch"
    if hits:
        return min(hits)[2]
    if kinds & PAPER_KINDS:
        return "research"
    if kinds & CODE_KINDS:
        return "open_source"
    return "news"


def event_weight(kind: str, text: str) -> float:
    if kind == "funding" and _BILLION.search(text):
        return 1.0
    return EVENT_WEIGHT[kind]


def discussion(items: list[Item], voice_weight: float = 0.0) -> float:
    """Breadth of credible talk. Credible voices (Signal: distinct authors kept by the voice filter,
    summed credibility) when we have them; otherwise comment counts on HN/Reddit threads.
    Saturates, so one giant thread can't max it out: ~3 strong voices or ~200 comments is 0.63."""
    comments = sum(it.comments or 0 for it in items if it.kind in ("hn", "reddit"))
    return max(1 - math.exp(-voice_weight / 3.0), 1 - math.exp(-comments / 200.0))


def freshness(kind: str, age_h: float) -> float:
    return max(FRESHNESS_FLOOR, 0.5 ** (max(age_h, 0.0) / HALF_LIFE_H[kind]))


def _independent_families(items: list[Item]) -> int:
    """Source families, not counting HN/Reddit reposts that nobody engaged with (the same blog URL
    posted to HN with 3 points is not independent confirmation)."""
    fams = set()
    for it in items:
        floor = LOW_ENGAGEMENT.get(it.kind)
        if floor is not None and (it.score or 0) < floor and (it.comments or 0) < 10:
            continue
        fams.add(score.source_family(it))
    return len(fams)


def burst_age_h(items: list[Item], first_seen: datetime | None, now: datetime) -> float:
    """Hours since the current burst started: the earliest activity within the last BURST_H hours.
    A long-lived topic ("Claude Code") that gets a real launch today is fresh again, as heat is."""
    recent = [t for it in items if (t := score.activity_time(it)) and t >= now - timedelta(hours=BURST_H)]
    start = min(recent) if recent else first_seen
    return max(0.0, (now - start).total_seconds() / 3600) if start else 0.0


def _engagement(it: Item) -> float:
    return float((it.score or 0) + (it.comments or 0) + (it.likes or 0) + (it.stars or 0))


def compute(items: list[Item], name: str, one_liner: str | None, heat: float | None, first_seen: datetime | None,
            now: datetime, voice_weight: float = 0.0) -> tuple[float, Parts]:
    """Importance 0-100 for one visible topic, with the parts that explain it."""
    kinds = {it.kind for it in items}
    families = {score.source_family(it) for it in items}
    independent = _independent_families(items)
    ranked = sorted(items, key=_engagement, reverse=True)
    titles = " ".join((it.title or "") for it in ranked[:20])
    head = f"{name}. {one_liner or ''}"

    owner, announced = actors.first_party([u for it in items for u in [it.url, *links._outbound_urls(it)] if u])
    kind = event_type(head, kinds, first_party=announced)
    if kind == "news":                 # the topic's own words say nothing; let the item titles decide
        kind = event_type(f"{head}. {titles}", kinds, first_party=announced)
    about = actors.subjects(head) or actors.subjects(titles)
    if owner:
        actor = (1.0 if owner.tier == 1 else 0.75) if announced else (0.8 if owner.tier == 1 else 0.6)
    elif about:
        actor = 0.7 if about[0].tier == 1 else 0.5
    else:
        actor = 0.3

    age_h = burst_age_h(items, first_seen, now)
    disc = discussion(items, voice_weight)
    attention = max(0.0, min(1.0, (heat or 0.0) / 100))
    parts = Parts(
        corroboration=min(len(families) - 1, 4) / 4 if families else 0.0,
        discussion=disc,
        actor=actor,
        event=event_weight(kind, f"{head}. {titles}"),
        attention=attention,
        substance=1.0 if (owner or kinds & PRIMARY_KINDS) else 0.0,
        freshness=freshness(kind, age_h),
        event_type=kind,
        first_party=owner.name if owner else None,
        about=about[0].name if about else None,
        families=len(families),
    )
    base = sum(w * getattr(parts, k) for k, w in WEIGHTS.items())
    value = 100 * base * parts.freshness
    noticed = attention >= 0.3 or disc >= 0.25 or independent >= 3
    speculative = bool(_SPECULATIVE.search(head))
    # Must-know: a major company's own launch or security news, confirmed by an independent source that
    # people actually engaged with, surfaces right away instead of waiting for discussion to build.
    if (owner and owner.tier == 1 and announced and kind in ("launch", "security") and independent >= 2
            and noticed and age_h <= 72 and not speculative):
        parts.must_know = True
        value = max(value, min(100.0, 80.0 + 0.2 * value))      # keeps must-knows in their own order
    # Same for a major company's launch we only see through coverage (no feed for its newsroom yet),
    # when the coverage is broad and active.
    elif (not owner and about and about[0].tier == 1 and kind in ("launch", "security") and independent >= 2
          and disc >= 0.5 and attention >= 0.4 and age_h <= 72 and not speculative):
        parts.must_know = True
        value = max(value, min(100.0, 75.0 + 0.2 * value))
    return round(value, 1), parts


def why(parts: Parts | dict) -> list[str]:
    """Plain-words reasons for the feed's "Why this is here" line, strongest first."""
    p = parts if isinstance(parts, dict) else parts.as_json()
    out = []
    if p.get("first_party"):
        out.append(f"Official {p['first_party']} news")
    elif p.get("about"):
        out.append(f"Involves {p['about']}")
    label = {"launch": "Launch", "security": "Security", "policy": "Policy or legal", "drama": "Industry drama",
             "product_change": "Product change",
             "research": "Research", "open_source": "Open source", "funding": "Funding or deal"}.get(p.get("event_type"))
    if label:
        out.append(label)
    if p.get("families", 0) >= 2:
        out.append(f"{p['families']} independent sources")
    if p.get("discussion", 0) >= 0.6:
        out.append("Widely discussed")
    return out[:3]
