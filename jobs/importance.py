"""Importance: is this news a builder would be worse off not knowing? (docs/importance.md)

Heat measures reaction: how much louder a topic is today than its own last week. Importance adds who
it comes from, what kind of event it is, how many independent sources and credible people carry it,
and whether there is a primary source. The feed ranks by importance; heat is one input (attention).

    base       = 0.10 corroboration + 0.35 discussion + 0.15 actor + 0.15 event + 0.15 attention + 0.10 substance
    importance = 100 x base x freshness(event type, age), then the must-know floor

Pure functions, no I/O, so every weight is unit-tested and can be backtested on stored days.
"""
from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone

from . import actors, links, score
from .models import Item

# Tuned on the golden-set eval (jobs/eval_golden.py): discussion by people outside the company is the
# strongest single signal that builders care; corroboration mostly double-counts it.
WEIGHTS = {"corroboration": 0.10, "discussion": 0.35, "actor": 0.15, "event": 0.15, "attention": 0.15,
           "substance": 0.10}

# Event types, checked in this order on the topic name, one-liner and item titles. Drama involving
# major companies or people is real industry news (anjali: "the Jensen Huang drama would be relevant"),
# so it weighs close to research; it just fades faster. Low-signal drama stays low through the other
# components (no major actor, few sources, thin discussion).
EVENT_WEIGHT = {"launch": 1.0, "security": 0.9, "product_change": 0.85, "policy": 0.8, "drama": 0.7,
                "research": 0.7, "open_source": 0.7, "funding": 0.7, "news": 0.5, "evergreen": 0.2}
HALF_LIFE_H = {"drama": 24, "news": 24, "evergreen": 24, "launch": 48, "open_source": 48, "product_change": 48,
               "research": 72, "funding": 72, "policy": 96, "security": 96}
EVERGREEN_FACTOR = 0.7         # Ask HN, tutorials, essays, listicles: fine reading, not news
INFERRED_LAUNCH_WEIGHT = 0.7   # a major company's own post with no event word: maybe a launch, maybe routine
OFFICIAL_SOFT_FLOOR = 40.0     # the same post before anyone engaged with it, for 2 days
OFFICIAL_FLOOR = 50.0          # a major company's own post that someone else picked up, for 3 days
EXPLOITED_FLOOR = 45.0         # a major vendor's product under active attack (a Windows zero-day), for 2 days
BREADTH_FLOOR = 70.0           # a huge security/launch/policy story from a tier-2 or unknown actor (an outage)
FRESHNESS_FLOOR = 0.25
BURST_H = 36                   # age counts from the start of the current burst, not the topic's first day

# The rule whose match comes first in the headline wins ("OpenAI launches X; critics push back" is a
# launch, "Critics push back on OpenAI's X launch" is drama); ties go to the earlier rule in this list.
_RULES: list[tuple[str, re.Pattern]] = [(k, re.compile(p, re.I)) for k, p in [
    ("security", r"\b(vulnerabilit\w*|vulnerable|CVE-\d+|exploited|exploits? (in|for|against|targeting|chain)|zero-click|"
                 r"breach(ed|es)?\b(?![- ]of[- ]contract)|outages?|went down|goes down|(is|are) down\b(?! (to|by|\d))|down for (many|users|everyone|hours)|"
                 r"security incident|post-?mortem|compromised|shipped with (a )?malicious|malicious (packages?|extensions?|code|npm|PyPI|updates?|commits?)|service disruption|disrupts? (\w+ ){0,2}(sites|services|access|thousands|millions)|"
                 r"was hacked|hacked\b|hackers? (stole|breached|accessed|leaked)|leak(ed|s)? .{0,25}(data|keys|credentials|tokens|passwords)|"
                 r"malware|zero-day|jailbreak\w*|prompt injection|supply[- ]chain attack|backdoor\w*|ransomware)"),
    ("policy", r"\b(lawsuits?|sues|sued|suing|court rul\w*|judge (rules|orders|blocks)|ruling\b(?! out)|regulat(ion|ors?|es)|antitrust|"
               r"FTC|DOJ|(?-i:SEC)\b|Securities and Exchange|European Commission|EU AI Act|AI Act|Congress\b(?! of)|Senate|"
               r"signs? (a |the )?bill|executive order|(is|was|been|are|were|gets?) banned|banned (from|in|by)|bans\b|"
               r"fine[sd]\b|fining|(FTC|EU|DOJ|SEC|CMA|regulators?|Commission|attorneys? general|prosecutors?|government|authorities)\b.{0,30}(probe|investigat\w+)|(probe|investigation) (into|of) (OpenAI|Google|Meta|Anthropic|Apple|Microsoft|Nvidia|Amazon|xAI|Tesla)|tariffs?|export (controls?|licen[cs]\w*)|"
               r"copyright (suit|case|ruling|claims?)|settle[sd]? .{0,30}(lawsuit|suit|case|claims))"),
    ("product_change", r"\b(kills|shuts? down|shutting down|sunsets?|sunsetting|discontinu\w*|deprecat\w*|retir(es|ed|ing)\b|"
                       r"cuts off|removes access|(drops|ends) support|end of life|recall(s|ed|ing)\b(?! \w+ (memory|ability))|price (increase|hike)s?|raises (API )?prices|ends free tier|removes free)"),
    ("drama", r"\b(fired\b(?! up)|fires (CEO|back)|ousted|resigns?|resigned|resignation|steps? down|feud\w*|controvers\w*|"
              r"backlash|accus\w*|alleg\w*|slams?|apologi[sz]\w*|scandal|walk(s|ed)? out|poach\w*|departs?|leaves for|"
              r"(exits?|leaves|joins|quits) (OpenAI|Google|Meta|Anthropic|Apple|Microsoft|xAI|Nvidia|DeepMind|Tesla|Amazon|the company)|"
              r"under fire|critici[sz]\w*|blasts (\w+ )?(CEO|critics|report|claims)|spat\b|"
              r"drama|push(es|ed)? back|fires back|outrage|firestorm|clash(es|ed)?|layoffs?|lays? off|job cuts|whistleblow\w*)"),
    ("funding", r"(\braise[sd]? [$€£]|\bfunding (round|from)|\bin (new )?funding\b|\bsecures? (\w+ )?funding|\bvaluation\b|"
                r"\bvalued at\b|\bSeries [A-F]\b|\bseed round\b|\binvests? ([$€£]|in\b)|\bacqui(res|red|sition|ring)\b|\bto acquire\b|"
                r"\bbuys \w+ for\b|\bmerger\b|\bIPO\b|\bgoes public\b|[$€£]\s?\d+(\.\d+)?\s?(B|bn|billion|M|million) deal)"),
    ("launch", r"\b(launch(es|ed|ing)\b(?! (an? |its )?(attack|campaign|bid|lawsuit|tirade|probe|investigation|review|appeal|offensive))|releas(es|ed|ing)\b|release\b|introduc(es|ed|ing) (?!to\b)|unveil\w*|announc(es|ed|ing)|"
               r"now available|generally available|(?-i:GA)\b|ships\b(?! (faster|with|by default))|shipped\b(?! with)|"
               r"rolls? out|rolling out|debuts?|is out\b|is here\b|is live\b|now live\b|now in (beta|preview)|"
               r"(?<!stock )(?<!shares )(?<!price )drops\b(?! (\d|by|to|below|after|out|support))|keynote|\w+ \d+ lineup\b|"
               r"open-sources?|open-weights?|now on Hugging Face|available (today|now|in)|"
               r"(new|newest|next-gen\w*)\b.{0,30}\b(model|models|chip|chips|GPU|GPUs|agent|version|API|feature|release)\b|"
               r"tops? (the )?leaderboard|price cuts?|cuts prices)"),
    ("research", r"\b(paper|preprint|arXiv|we (find|show|propose)|researchers (find|show)|benchmark\w*|theorem|conjecture|"
                 r"proves?|disproves?|proof of (the|a) |new results?|study (finds|shows)|(risk|safety|threat|transparency|technical|research) report|"
                 r"system card|model card|white ?paper|interpretability|alignment (research|faking))"),
]]
# Fine to read, not news: forum threads, how-tos, essays and listicles. Checked before the rules above.
_EVERGREEN = re.compile(r"(^\s*(Ask|Tell|Show|Launch) HN\b|\bhow to\b|\btutorial\b|\bguide to\b|\bvisual guide\b|"
                        r"\bintroduction to\b|\b\d+ (\w+ )?(best|ways|tools|tips|things|lessons|reasons)\b|\btips\b|\bwhy I\b|"
                        r"\bI (built|made|think|wrote|stopped|switched|quit)\b|\bwhat I learned\b|\blessons (from|learned)\b|"
                        r"\bmy (experience|journey|take)\b|\b(an )?essay\b|\bopinion\b|\blisticle\b|\bside projects?\b|\b(year|\d{4}) in review\b|\blook(s|ing)? back\b|\bretrospective\b|\brecap\b)", re.I | re.M)
_RETROSPECTIVE = re.compile(r"\b((year|\d{4}) in review|look(s|ing)? back|retrospective|recap)\b", re.I)
# Not yet real: a launch that is only rumoured or planned is never must-know.
# Hedges in a "why it matters" clause ("which could reshape coding") are not speculation.
_SPECULATIVE = re.compile(r"\b(rumou?rs?|rumou?red|reportedly|reports? (say|claim)|is said to|leak(ed|s)? (roadmap|plans?)|"
                          r"teases?|teased|coming (soon|next)|preview of upcoming|hints? at|"
                          r"(will|plans? to|planning to|expected to|set to|to) (launch|release|unveil|announce|ship))\b", re.I)
_HN_THREAD = re.compile(r"\s*(Ask|Tell|Show|Launch) HN\b")
# "Tiny lab releases a model that beats GPT-5" is not OpenAI news: who a story is about comes before these.
_COMPARED = re.compile(r"\b(beats?|beating|outperform\w*|vs\.?|versus|than|rivals?|rivaling|takes on|"
                       r"alternative to|competitor to|compared (to|with)|on par with|matches)\b", re.I)
_EXPLOITED = re.compile(r"\b(actively exploited|exploited in the wild|(mass|widespread|active) exploitation|"
                        r"under (active )?exploitation|exploited (zero|0)-days?|(zero|0)-days? (is |are )?(being )?exploited)\b", re.I)
_BILLION = re.compile(r"[$€£]\s?\d+(\.\d+)?\s?(B|bn|billion|T|trillion)\b", re.I)
PAPER_KINDS = {"arxiv", "hf_paper"}
LOW_ENGAGEMENT = {"hn": score.HN_INDEPENDENT_POINTS, "reddit": score.HN_INDEPENDENT_POINTS}      # a repost below this (points) doesn't count as independent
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
    announced: bool = False          # first_party posted it on its newsroom/blog/X, not only a repo or model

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
    if "launch" in names and "security" in names:
        return "security"                    # "extension shipped with a malicious prompt"
    if first_party and "launch" in names:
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
        if floor is not None and (it.score or 0) < floor and (it.comments or 0) < 20:
            continue
        fams.add(score.source_family(it))
    return len(fams)


def _aware(t: datetime | None) -> datetime | None:
    return t.replace(tzinfo=timezone.utc) if t is not None and t.tzinfo is None else t


def _when(it: Item) -> datetime | None:
    """When an item happened. Repos and models are re-fetched every run, so their fetched_at says
    nothing about when the news broke; use their own date (often old, so they rarely count)."""
    return _aware(it.posted_at if it.kind in score.STICKY_KINDS else (it.posted_at or it.fetched_at))


def burst_age_h(items: list[Item], first_seen: datetime | None, now: datetime) -> float:
    """Hours since the current burst started: the earliest activity within BURST_H hours before the
    newest activity. A long-lived topic ("Claude Code") that gets a real launch today is fresh again,
    as heat is. The window is anchored to the newest activity, not to now, so with no new activity
    the age only grows: a topic never gets fresher just because an old item left the window."""
    now, first_seen = _aware(now), _aware(first_seen)
    times = [min(t, now) for it in items if (t := _when(it))]     # a future date (clock or zone slip) counts as now
    if not times:
        return max(0.0, (now - first_seen).total_seconds() / 3600) if first_seen else 0.0
    latest = max(times)
    start = min(t for t in times if t >= latest - timedelta(hours=BURST_H))
    return max(0.0, (now - start).total_seconds() / 3600)


def _recent(items: list[Item], now: datetime) -> list[Item]:
    now = _aware(now)
    return [it for it in items if (t := _when(it)) and t >= now - timedelta(hours=BURST_H)]


def _urls(it: Item) -> list[str]:
    return [u for u in [it.url, *links._outbound_urls(it)] if u]


def _announcement_age_h(items: list[Item], owner: actors.Actor, now: datetime) -> float | None:
    """Age of the newest item that carries the owner's own announcement: its post, or an HN/Reddit/X thread
    linking it. A blog or news article that merely links the announcement counts only when nothing else
    does (no feed for that newsroom), and then the earliest one: a follow-up post days later ("GPT-6.3 Astra
    is a beast at video") must not restart the 72-hour must-know window."""
    now = _aware(now)
    def owned(urls: list[str]) -> bool:
        return any(u and actors.owner_of_url(u) is owner and not actors.is_code_url(u) for u in urls)
    direct, coverage = [], []
    for it in items:
        if not (t := _when(it)):
            continue
        age = (now - t).total_seconds() / 3600
        if owned([it.url] if it.source in ("rss", "news") else _urls(it)):
            direct.append(age)
        elif owned(_urls(it)):
            coverage.append(age)
    if direct:
        return min(direct)
    return max(coverage) if coverage else None


_QUESTION = re.compile(r"^\s*(how|why|what|when|where|who|is|are|can|should|does|do)\b|\?\s*$", re.I)


def _looks_like_product(name: str | None, owner: actors.Actor | None, ranked: list[Item]) -> bool:
    """A verbless first-party topic is a launch only when it is named like a product or model (it carries
    a version number or one of the company's product names), not like an explainer ("How much water
    does AI use?") or a theme the namer made up ("AI Sustainability Metrics")."""
    name = name or ""
    if _QUESTION.search(name) or (ranked and _QUESTION.search(ranked[0].title or "")):
        return False
    product = name.replace(owner.name, "") if owner else name      # "OpenAI Residency" is not a product name
    return bool(re.search(r"\d", name)) or any(a is owner for a in actors.subjects(product))


def _engagement(it: Item) -> float:
    return float((it.score or 0) + (it.comments or 0) + (it.likes or 0) + (it.stars or 0))


def compute(items: list[Item], name: str, one_liner: str | None, heat: float | None, first_seen: datetime | None,
            now: datetime, voice_weight: float = 0.0) -> tuple[float, Parts]:
    """Importance 0-100 for one visible topic, with the parts that explain it."""
    kinds = {it.kind for it in items}
    independent = _independent_families(items)
    # Social posts (creators on X, Bluesky) carry far more likes than a launch thread, and their
    # chatty titles ("I think", "I made") read as evergreen: they never set the event type.
    ranked = sorted((it for it in items if it.source not in ("x", "bsky")), key=_engagement, reverse=True)
    titles = " ".join((it.title or "") for it in ranked[:20])
    head = f"{name or ''}. {one_liner or ''}"

    owner, announced = actors.first_party([u for it in items for u in _urls(it)])
    major_announced = bool(owner and owner.tier == 1 and announced)
    kind = event_type(head, kinds, first_party=announced)
    if kind == "news":                 # the topic's own words say nothing; let the item titles decide
        kind = event_type(f"{head}. {titles}", kinds, first_party=announced)
    lead = _COMPARED.split(head, maxsplit=1)[0]
    lead_about = actors.subjects(lead)
    about = lead_about or actors.subjects(head) or actors.subjects(titles)
    # Evergreen (Ask HN, how-tos, essays, listicles): the topic's name says so, or most of its top
    # threads do. Never for real events (security, policy, drama, money) or a major company's launch;
    # a major company's own tips post is plain news.
    top = [it.title or "" for it in ranked[:3]]
    named_evergreen = bool(_EVERGREEN.search(name or ""))
    mostly_evergreen = bool(top) and (2 * sum(bool(_EVERGREEN.search(t)) for t in top) > len(top)
                                      or bool(_HN_THREAD.match(top[0])))
    inferred_launch = False
    if major_announced:
        if named_evergreen or _RETROSPECTIVE.search(head):
            kind = "news"
        elif kind == "news" and _looks_like_product(name, owner, ranked):
            # Its own announcement described without a verb ("GPT-5.1", "a faster, warmer update") is a
            # launch, but only big discussion makes it must-know.
            kind, inferred_launch = "launch", True
    elif ((_EVERGREEN.search(head) or mostly_evergreen) and kind in ("news", "launch", "research", "open_source")
          and not (lead_about and lead_about[0].tier == 1 and kind == "launch")):
        kind = "evergreen"
    if owner:
        actor = (1.0 if owner.tier == 1 else 0.75) if announced else (0.8 if owner.tier == 1 else 0.6)
    elif about:
        actor = 0.7 if about[0].tier == 1 else 0.5
    else:
        actor = 0.3

    age_h = burst_age_h(items, first_seen, now)
    disc = discussion(items, voice_weight)
    recent = _recent(items, now)
    # Only threads from the last BURST_H hours count as talk "now". Signal voices are left out here: they are
    # captured for the day's top trends over 3 days, so they would keep yesterday's leader "noticed" forever.
    recent_disc = discussion(recent)
    recent_independent = _independent_families(recent)
    attention = max(0.0, min(1.0, (heat or 0.0) / 100))
    parts = Parts(
        corroboration=min(max(independent - 1, 0), 4) / 4,
        discussion=disc,
        actor=actor,
        event=INFERRED_LAUNCH_WEIGHT if inferred_launch else event_weight(kind, f"{head}. {titles}"),
        attention=attention,
        substance=1.0 if (owner or kinds & PRIMARY_KINDS) else 0.0,
        # Heat only counts the last 24h, so a hot topic is current whatever its items' dates say
        # (a repo created last month that is trending on GitHub today).
        freshness=max(freshness(kind, age_h), attention),
        event_type=kind,
        first_party=owner.name if owner else None,
        about=about[0].name if about else None,
        families=independent,
        announced=bool(owner and announced),
    )
    base = sum(w * getattr(parts, k) for k, w in WEIGHTS.items())
    value = 100 * base * parts.freshness
    if kind == "evergreen":
        value *= EVERGREEN_FACTOR
    # Noticed now: real attention, fresh discussion, or several independent outlets.
    noticed = attention >= 0.45 or recent_disc >= 0.4 or recent_independent >= 3
    speculative = bool(_SPECULATIVE.search(head))
    big_event = kind in ("launch", "security")
    # Someone outside the company actually engaged: a thread with real points or comments.
    engaged = any(it.kind in ("hn", "reddit") and ((it.score or 0) >= 100 or (it.comments or 0) >= 50) for it in items)
    ann_age = _announcement_age_h(items, owner, now) if major_announced else None
    # Must-know: a major company's own launch or security news, announced in the last 3 days and
    # confirmed by an independent source that people actually engaged with, surfaces right away
    # instead of waiting for discussion to build.
    if (major_announced and big_event and independent >= 2 and noticed and age_h <= 72
            and ann_age is not None and ann_age <= 72 and not speculative
            and (not inferred_launch or (recent_disc >= 0.6 and attention >= 0.6))):
        parts.must_know = True
        value = max(value, min(100.0, 80.0 + 0.2 * value))      # keeps must-knows in their own order
    # Same for a major company's launch we only see through coverage (no feed for its newsroom yet, or
    # the link is a partner's page or the company's repo), when the coverage is broad and active.
    elif (not major_announced and lead_about and lead_about[0].tier == 1 and big_event and independent >= 2
          and recent_disc >= 0.5 and attention >= 0.4 and age_h <= 72 and not speculative):
        parts.must_know = True
        value = max(value, min(100.0, 75.0 + 0.2 * value))
    # A major company's own post that someone else picked up stays visible for three days, even after
    # the 24h heat window has moved on (a risk report, a policy paper, a pricing change).
    elif (major_announced and kind in ("launch", "security", "policy", "research", "product_change") and not inferred_launch
          and ann_age is not None and not speculative):
        if engaged and ann_age <= 72:
            value = max(value, min(100.0, OFFICIAL_FLOOR + 0.1 * value))
        elif ann_age <= 48:      # nobody has picked it up yet, but it is the company's own news
            value = max(value, min(100.0, OFFICIAL_SOFT_FLOOR + 0.1 * value))
    # A story everyone is talking about (a Cloudflare outage) ranks high whoever it is from.
    elif (kind in ("security", "launch", "policy") and independent >= 2 and recent_disc >= 0.9
          and attention >= 0.85 and (recent_independent >= 3 or owner or about) and age_h <= 72 and not speculative):
        value = max(value, min(100.0, BREADTH_FLOOR + 0.2 * value))
    # A major vendor's product under active attack matters to anyone running it, even before HN notices.
    # Applied on its own (not in the chain above) so it never blocks a higher floor, and it only ends,
    # so it can't make a score jump up as time passes. The topic's own words must say it is exploited.
    head_about = lead_about or actors.subjects(head)
    if (kind == "security" and head_about and head_about[0].tier == 1 and age_h <= 48 and not speculative
            and _EXPLOITED.search(head)):
        value = max(value, min(100.0, EXPLOITED_FLOOR + 0.1 * value))
    return round(value, 1), parts


def why(parts: Parts | dict) -> list[str]:
    """Plain-words reasons for the feed's "Why this is here" line, strongest first."""
    p = parts if isinstance(parts, dict) else parts.as_json()
    out = []
    if p.get("first_party") and p.get("announced", True):
        out.append(f"Official {p['first_party']} news")
    elif p.get("first_party"):
        out.append(f"Released by {p['first_party']}")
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


# Flagship announcement channels of the tier-1 AI labs. A launch, security or policy post here shows on the
# Radar before a second source picks it up (DECISIONS.md, 2026-12-13). High-volume company feeds (AWS
# What's New, GitHub Changelog, the general Google and Microsoft blogs) stay under the two-source rule.
# Each tier-1 lab's own blog or newsroom channel, mapped to the lab. Meta is left out: its only feed is the
# about.fb.com newsroom, which is mostly Facebook and Instagram product news. xAI's site now serves its
# news from spacexsi.com/news (see config.SITEMAPS).
OFFICIAL_CHANNELS = {
    "openai.com": "OpenAI", "anthropic.com": "Anthropic", "claude.com": "Anthropic",
    "deepmind.google": "Google", "blog.google/technology/ai": "Google",
    "x.ai": "xAI", "spacexsi.com/news": "xAI",
}
OFFICIAL_EVENTS = ("launch", "security", "policy")


def _channel_owner(url: str) -> str | None:
    m = re.match(r"https?://(?:www\.)?([^/?#]+)(/[^?#]*)?", url or "")
    if not m:
        return None
    host, path = m.group(1).lower(), (m.group(2) or "/").lower()
    for ch, owner in OFFICIAL_CHANNELS.items():
        dom, _, prefix = ch.partition("/")
        if not (host == dom or host.endswith("." + dom)):
            continue
        if not prefix or path == "/" + prefix or path.startswith("/" + prefix + "/"):
            return owner
    return None


def _on_channel(url: str) -> bool:
    return _channel_owner(url) is not None


def official_post(items: list[Item], name: str | None, one_liner: str | None) -> bool:
    """True when the topic holds a tier-1 AI lab's own launch, security or policy post from its blog or
    newsroom feed. Tips, how-tos and year-in-review posts don't count."""
    posts = [it for it in items if it.source == "rss" and _on_channel(it.url)]
    if not posts:
        return False
    owner = next((a for a in actors.ACTORS if a.name == _channel_owner(posts[0].url)), None)
    if not owner or owner.tier != 1:
        return False
    titles = " ".join(it.title or "" for it in posts)
    head = f"{name or ''}. {one_liner or ''}. {titles}"
    if _EVERGREEN.search(titles) or _RETROSPECTIVE.search(head):
        return False
    return event_type(head, {it.kind for it in items}, first_party=True) in OFFICIAL_EVENTS
