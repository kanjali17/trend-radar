"""Voice filter: keep posts from credible people that say something real, drop the noise.

Pure functions, no network. Every post gets a VoiceVerdict: kept with a tier, a role and the
reasons it was kept, or dropped with one reject code. The reject codes feed the "filter receipt"
on the feed ("We read 1,284 posts. 61 made the cut: 412 were engagement bait, ...").

Works for X posts (account metadata from the X API) and HN comments (karma and account age
from the HN API), so the screen runs on free sources before the X key exists.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from .voices_allowlist import KNOWN_VOICES

# Reject codes, in the order they are checked. The UI shows them as receipt lines.
REJECT_CODES = ("spam", "bait", "promo", "new_account", "low_credibility", "hype_only", "too_short", "off_topic", "duplicate")
TIERS = ("known", "practitioner", "established")

PRIMARY_DOMAINS = (
    "arxiv.org", "github.com", "huggingface.co", "openreview.net", "paperswithcode.com", "aclanthology.org",
    "proceedings.mlr.press", "papers.nips.cc", "nature.com", "science.org", "biorxiv.org",
)
# Official docs sites. A bare "docs." prefix is not enough: docs.google.com hosts anyone's file.
PRIMARY_DOCS_HOSTS = (
    "docs.anthropic.com", "platform.openai.com", "ai.google.dev", "developers.googleblog.com", "docs.mistral.ai",
    "docs.python.org", "pytorch.org", "docs.nvidia.com", "developer.nvidia.com", "docs.github.com",
    "developer.apple.com", "learn.microsoft.com", "docs.vllm.ai", "research.google", "ai.meta.com",
    "openai.com", "anthropic.com", "deepmind.google", "mistral.ai", "qwenlm.github.io",
)

BAIT = [
    r"\b(like|rt|repost|retweet)\s*(\+|and|&|/)\s*(follow|comment|reply|retweet|rt)\b",
    r"\b(comment|reply)\b.{0,40}\b(and|&)\s+i(\s+will|'ll)\s+(dm|send)\b",
    r"\bfollow\s+(me\s+)?for\s+more\b", r"\bfollow\s+me\s*[.!]*$",
    r"\bbookmark\s+(this\s+)?(for\s+later|before)\b",
    r"\bdrop\s+an?\s+\S+\s+(below|in the comments)\b",
    r"\bwho\s+else\s+(agrees|thinks)\b",
    r"\bagree\s*\?\s*$",
    r"\byou('|\s+a)re\s+(not\s+ready|falling\s+behind|being\s+left\s+behind)\b",
    r"\b(nobody|no\s+one)('s|\s+is)\s+talking\s+about\s+(this|it)\b",
    r"\b(\d+|these)\s+(ai\s+)?(tools|prompts|websites|hacks)\s+(that\s+)?(will|to)\s+(replace|10x|make\s+you)\b",
    r"\bsave\s+(this|it)\s+(before|now)\b",
    r"\bi(\s+will|'ll)\s+dm\s+you\b",
]
SPAM = [
    r"\b(airdrop|presale|pre-sale|whitelist\s+spot|giveaway|free\s+mint|pump\s+(and|&)\s+dump|pump\.fun)\b",
    r"\b(link\s+in\s+(my\s+)?bio|use\s+my\s+code|promo\s+code|discount\s+code|affiliate\s+link)\b",
    r"\b(onlyfans|telegram\s+group|whatsapp\s+group)\b",
    r"\b(100x|1000x)\s+(gem|coin|returns?)\b",
]
HYPE = [
    r"\b(game[- ]?changer|mind[- ]?blowing|insane|crazy|wild|huge|massive|unbelievable|breaking)\b",
    r"\brip\s+\w+\b", r"\bit'?s\s+over\b", r"\bchanges\s+everything\b", r"\bagi\s+(is\s+)?(here|achieved)\b",
    r"🤯|🚀{2,}|🔥{2,}|👇",
]
ROLES = [
    ("Researcher", r"\b(research(er| scientist| engineer)?|phd|ph\.d|professor|prof\.|postdoc|scientist|faculty|lab)\b"),
    ("Engineer", r"\b(engineer|swe|developer|dev\b|programmer|maintainer|contributor|cto|architect|kernel)\b"),
    ("Founder", r"\b(founder|co-?founder|ceo)\b"),
    ("Journalist", r"\b(journalist|reporter|editor|correspondent|newsletter|writer at)\b"),
    ("Investor", r"\b(vc|investor|partner at|general partner|angel)\b"),
]
_BAIT = [re.compile(p, re.I | re.M) for p in BAIT]
_SPAM = [re.compile(p, re.I) for p in SPAM]
_HYPE = [re.compile(p, re.I) for p in HYPE]
# A measurement, not just any digit ("GPT-5" is a name, "71%" is a result).
_MEASURE = re.compile(r"\d+(\.\d+)?\s*(%|x\b|ms\b|s\b|tok|tokens|b\b|gb\b|k\b|m\b|points?|pts|hours?|min)", re.I)
_ROLES = [(name, re.compile(p, re.I)) for name, p in ROLES]

MIN_ACCOUNT_DAYS = 90
MIN_CHARS = 60
KEEP_SCORE = 0.5


@dataclass
class Author:
    source: str                         # x | hn | bsky
    handle: str
    name: str | None = None
    bio: str | None = None
    followers: int | None = None
    following: int | None = None
    listed: int | None = None           # X lists the account is on: other people curating it
    created_at: datetime | None = None
    verified_type: str | None = None    # X: blue | business | government | none
    karma: int | None = None            # HN


@dataclass
class Post:
    source: str
    external_id: str
    url: str
    text: str
    author: Author
    likes: int = 0
    reposts: int = 0
    replies: int = 0
    links: list[str] = field(default_factory=list)
    posted_at: datetime | None = None


@dataclass
class VoiceVerdict:
    keep: bool
    reject: str | None = None           # one of REJECT_CODES when dropped
    tier: str | None = None             # one of TIERS when kept
    role: str | None = None
    credibility: float = 0.0            # 0..1, weights the post in sentiment
    sourced: bool = False               # links a paper, repo, docs or model card
    reasons: list[str] = field(default_factory=list)   # why kept, shown on the post


def _any(patterns, text: str) -> bool:
    return any(p.search(text) for p in patterns)


def is_primary_link(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower().removeprefix("www.")
    if host == "docs.google.com":
        return False
    return any(host == d or host.endswith("." + d) for d in PRIMARY_DOMAINS + PRIMARY_DOCS_HOSTS)


def role_of(bio: str | None) -> str | None:
    for name, pat in _ROLES:
        if bio and pat.search(bio):
            return name
    return None


def _strip(text: str) -> str:
    """Text without links, mentions and hashtags: what the person actually wrote."""
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"[@#$]\w+", "", text)
    return re.sub(r"\s+", " ", text).strip()


def fingerprint(text: str, links: list[str] | None = None) -> str | None:
    """Near-duplicate key: copy-pasted posts and lightly edited reposts collapse to one.
    None for posts too short to call copies (two link-only posts about different papers)."""
    words = re.findall(r"[a-z0-9]+", _strip(text).lower())
    if len(words) < 6:
        return None
    key = " ".join(words[:30]) + "|" + " ".join(sorted(u for u in (links or []) if is_primary_link(u)))
    return hashlib.sha1(key.encode()).hexdigest()[:16]


def _aware(dt: datetime | None) -> datetime | None:
    return dt.replace(tzinfo=timezone.utc) if dt and dt.tzinfo is None else dt


def _mentions(term: str, text: str) -> bool:
    """Whole-word, case-insensitive; "ACE-Music-V1" also matches "ACE Music V1" and "GPT 6.3" "GPT-6.3",
    since X phrase search ignores that punctuation and returns both."""
    parts = [re.escape(p) for p in re.split(r"[\s\-_]+", term.replace("’", "'").strip()) if p]
    return bool(parts) and bool(re.search(r"(?<!\w)" + r"[\s\-_]?".join(parts) + r"(?!\w)", text, re.I))


def credibility(a: Author, now: datetime) -> tuple[float, str | None, list[str]]:
    """Account credibility in 0..1, the tier it earns, and why. Popularity alone is not enough:
    a big account with no role, no curation (lists) and a follow-farming pattern scores low."""
    if a.source == "x" and a.handle.lower() in KNOWN_VOICES:
        return 1.0, "known", [KNOWN_VOICES[a.handle.lower()]]
    reasons: list[str] = []
    s = 0.0
    role = role_of(a.bio)
    if a.source == "hn":
        karma = a.karma or 0
        s += 0.6 if karma >= 5000 else 0.45 if karma >= 1000 else 0.4 if karma >= 500 else 0.3 if karma >= 200 else 0.0
        if karma >= 1000:
            reasons.append(f"{karma:,} HN karma")
    else:
        f = a.followers or 0
        s += 0.35 if f >= 50_000 else 0.3 if f >= 10_000 else 0.2 if f >= 2_000 else 0.1 if f >= 500 else 0.0
        if a.listed and f and a.listed >= max(20, 0.005 * f):
            s += 0.2
            reasons.append(f"On {a.listed:,} curated lists")
        if a.following and f < 5_000 and a.following > 5 * max(f, 1):
            s -= 0.2                    # follows thousands to get follow-backs
        if a.verified_type in ("business", "government"):
            s += 0.2
            reasons.append("Verified organization")
    created = _aware(a.created_at)
    if created and (now - created) >= timedelta(days=3 * 365):
        s += 0.1
    if role:
        s += 0.3 if role in ("Researcher", "Engineer") else 0.2
        reasons.append(role)
    s = max(0.0, min(1.0, s))
    tier = "practitioner" if role in ("Researcher", "Engineer", "Founder") else "established"
    return s, tier, reasons


BREAKOUT_MIN_LIKES = 1000
BREAKOUT_MIN_RATIO = 10
BREAKOUT_FLOOR = 50.0          # same floor as score.BREAKOUT_FLOOR
BREAKOUT_WEIGHT = 0.35         # a rescued post counts in the mood, but less than an established voice


def breakout_reach(p: Post) -> int | None:
    """How many times the author's usual reach this post got, if it is breaking out; else None.
    Usual reach uses the breakout rail's baseline (score.breakout_ratio): max(1% of followers, 50).
    A real small creator has some audience (100+ followers or a curated list), and real attention
    comes with replies and reposts; bought likes rarely do."""
    a = p.author
    if a.source != "x" or ((a.followers or 0) < 100 and not (a.listed or 0)):
        return None
    likes = p.likes or 0
    talk = (p.reposts or 0) + (p.replies or 0)
    if likes < BREAKOUT_MIN_LIKES or talk < 0.02 * likes:
        return None
    ratio = (likes + talk) / max(BREAKOUT_FLOOR, 0.01 * (a.followers or 0))
    return int(ratio) if ratio >= BREAKOUT_MIN_RATIO else None


def judge(p: Post, now: datetime | None = None, topic_terms: list[str] | None = None) -> VoiceVerdict:
    """Keep or drop one post. Order matters: content noise is rejected before account checks,
    so the receipt counts bait as bait even when it comes from a large account."""
    now = now or datetime.now(timezone.utc)
    text = (p.text or "").replace("’", "'").replace("‘", "'")
    plain = _strip(text)
    sourced = any(is_primary_link(u) for u in p.links)
    hashtags = len(re.findall(r"#\w+", text))
    cashtags = len(re.findall(r"\$[A-Za-z]{2,6}\b", text))

    if _any(_SPAM, text) or hashtags > 4:
        return VoiceVerdict(False, "spam")
    if _any(_BAIT, text):
        return VoiceVerdict(False, "bait")
    if cashtags > 2:
        return VoiceVerdict(False, "promo")

    a = p.author
    known = a.source == "x" and a.handle.lower() in KNOWN_VOICES
    created = _aware(a.created_at)
    if not known and created and (now - created) < timedelta(days=MIN_ACCOUNT_DAYS):
        return VoiceVerdict(False, "new_account")
    cred, tier, reasons = credibility(a, now)
    if sourced:
        cred = min(1.0, cred + 0.3)
        reasons = ["Links a primary source"] + reasons
    reach = breakout_reach(p) if cred < KEEP_SCORE else None
    if reach:
        # Small creators count when a post travels far beyond their usual audience (a math result from a
        # 900-follower account with 40k likes). Content checks above and below still apply, and the post
        # weighs less in the mood than an established voice.
        cred = max(cred, BREAKOUT_WEIGHT)
        reasons = [f"Breaking out: {reach}x their usual reach"] + reasons
    elif cred < KEEP_SCORE:
        return VoiceVerdict(False, "low_credibility", credibility=cred)

    hype = sum(len(pat.findall(text)) for pat in _HYPE)
    has_detail = sourced or bool(_MEASURE.search(plain)) or len(plain) >= 200
    if hype >= 2 and not has_detail:
        return VoiceVerdict(False, "hype_only", credibility=cred)
    if len(plain) < MIN_CHARS and not sourced:
        return VoiceVerdict(False, "too_short", credibility=cred)
    if topic_terms and not any(_mentions(t, text) for t in topic_terms if t):
        return VoiceVerdict(False, "off_topic", credibility=cred)
    return VoiceVerdict(True, tier=tier, role=role_of(a.bio) or (KNOWN_VOICES.get(a.handle.lower()) if known else None),
                        credibility=round(cred, 3), sourced=sourced, reasons=reasons[:3])


def screen(posts: list[Post], now: datetime | None = None, topic_terms: list[str] | None = None
           ) -> tuple[list[tuple[Post, VoiceVerdict]], dict[str, int]]:
    """Judge a batch. Returns (kept posts with verdicts, receipt counts by reject code).
    Duplicates keep the most credible copy."""
    now = now or datetime.now(timezone.utc)
    receipt = {code: 0 for code in REJECT_CODES}
    kept: dict[str, tuple[Post, VoiceVerdict]] = {}
    for p in posts:
        v = judge(p, now, topic_terms)
        if not v.keep:
            receipt[v.reject] += 1
            continue
        fp = fingerprint(p.text, p.links) or f"{p.source}:{p.external_id}"
        if fp in kept:
            receipt["duplicate"] += 1
            if v.credibility > kept[fp][1].credibility:
                kept[fp] = (p, v)
            continue
        kept[fp] = (p, v)
    out = sorted(kept.values(), key=lambda pv: (-pv[1].credibility, -(pv[0].likes + pv[0].reposts)))
    return out, receipt
