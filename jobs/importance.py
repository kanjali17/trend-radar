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
from datetime import datetime

from . import actors, score
from .models import Item

WEIGHTS = {"corroboration": 0.20, "discussion": 0.20, "actor": 0.15, "event": 0.15, "attention": 0.20,
           "substance": 0.10}

# Event types, checked in this order on the topic name, one-liner and item titles. Drama involving
# major companies or people is real industry news (anjali: "the Jensen Huang drama would be relevant"),
# so it weighs close to research; it just fades faster. Low-signal drama stays low through the other
# components (no major actor, few sources, thin discussion).
EVENT_WEIGHT = {"launch": 1.0, "security": 0.9, "policy": 0.8, "drama": 0.7, "research": 0.7,
                "open_source": 0.7, "funding": 0.7, "news": 0.5}
HALF_LIFE_H = {"drama": 24, "news": 36, "launch": 48, "open_source": 48, "research": 72, "funding": 72,
               "policy": 96, "security": 96}
FRESHNESS_FLOOR = 0.25

_RULES: list[tuple[str, re.Pattern]] = [(k, re.compile(p, re.I)) for k, p in [
    ("security", r"\b(vulnerab\w*|CVE-\d|exploit\w*|breach\w*|outage|down for|hack(ed|ers?)?|leak(ed|s)? (data|keys|credentials)|"
                 r"malware|zero-day|jailbreak\w*|prompt injection|supply[- ]chain attack)\b"),
    ("policy", r"\b(lawsuit|sues?|sued|court|judge|ruling|regulat\w*|antitrust|FTC|DOJ|SEC|EU AI Act|AI Act|"
               r"Congress|Senate|signs? (a |the )?bill|executive order|bans?|banned|tariff\w*|export controls?|copyright)\b"),
    ("drama", r"\b(fired|ousted|resign\w*|steps? down|quits?|feud|controvers\w*|backlash|accus\w*|slams?|"
              r"apologi[sz]\w*|scandal|rift|walk(s|ed)? out|poach\w*|leaves? (OpenAI|Google|Meta|Anthropic|Apple|Microsoft|xAI)|"
              r"under fire|criticis\w*|blasts?|spat|drama)\b"),
    ("funding", r"\b(raises?|raised|funding|valuation|valued at|Series [A-F]|seed round|acqui(res?|red|sition)|"
                r"buys|merger|IPO|goes public)\b"),
    ("launch", r"\b(launch\w*|releas\w*|introduc\w*|unveil\w*|announc\w*|now available|generally available|GA\b|"
               r"ships?|shipped|rolls? out|rolling out|debuts?|opens? (up )?access|pricing|price cut|preview)\b"),
    ("research", r"\b(paper|study|benchmark|we find|researchers|arXiv|preprint|proof|theorem|conjecture)\b"),
]]
_BILLION = re.compile(r"\$\s?\d+(\.\d+)?\s?(B|bn|billion|T|trillion)\b", re.I)
PAPER_KINDS = {"arxiv", "hf_paper"}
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


def event_type(text: str, kinds: set[str]) -> str:
    for name, rx in _RULES:
        if rx.search(text):
            return name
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


def compute(items: list[Item], name: str, one_liner: str | None, heat: float, first_seen: datetime | None,
            now: datetime, voice_weight: float = 0.0) -> tuple[float, Parts]:
    """Importance 0-100 for one visible topic, with the parts that explain it."""
    kinds = {it.kind for it in items}
    families = {score.source_family(it) for it in items}
    titles = " ".join((it.title or "") for it in items[:20])
    text = f"{name}. {one_liner or ''}. {titles}"

    kind = event_type(f"{name}. {one_liner or ''}", kinds)
    if kind == "news":                 # the topic's own words say nothing; let the item titles decide
        kind = event_type(text, kinds)

    owner = actors.first_party([it.url for it in items if it.url])
    about = actors.subjects(f"{name}. {one_liner or ''}") or actors.subjects(titles)
    if owner:
        actor = 1.0 if owner.tier == 1 else 0.75
    elif about:
        actor = 0.7 if about[0].tier == 1 else 0.5
    else:
        actor = 0.3

    corroboration = min(len(families) - 1, 4) / 4 if families else 0.0
    substance = 1.0 if (owner or kinds & PRIMARY_KINDS) else 0.0
    age_h = (now - first_seen).total_seconds() / 3600 if first_seen else 0.0
    parts = Parts(
        corroboration=corroboration,
        discussion=discussion(items, voice_weight),
        actor=actor,
        event=event_weight(kind, text),
        attention=max(0.0, min(1.0, (heat or 0.0) / 100)),
        substance=substance,
        freshness=freshness(kind, age_h),
        event_type=kind,
        first_party=owner.name if owner else None,
        about=about[0].name if about else None,
        families=len(families),
    )
    base = sum(w * getattr(parts, k) for k, w in WEIGHTS.items())
    value = 100 * base * parts.freshness
    # Must-know: a major company's own launch or security news, confirmed by an independent source,
    # surfaces right away instead of waiting for discussion to build.
    if owner and owner.tier == 1 and kind in ("launch", "security") and len(families) >= 2 and age_h <= 72:
        parts.must_know = True
        value = max(value, min(100.0, 80.0 + 0.2 * value))     # keeps must-knows in their own order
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
             "research": "Research", "open_source": "Open source", "funding": "Funding or deal"}.get(p.get("event_type"))
    if label:
        out.append(label)
    if p.get("families", 0) >= 2:
        out.append(f"{p['families']} independent sources")
    if p.get("discussion", 0) >= 0.6:
        out.append("Widely discussed")
    return out[:3]
