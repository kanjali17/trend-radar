"""Stance per kept post, and the topic's mood: credibility-weighted shares of each stance.

One LLM call per topic labels every kept post and must quote the post. A label whose quote is
not in the post is dropped (the post still shows, it just doesn't count toward the mood), so the
mood is always backed by words people actually wrote. Without an LLM, a small word list labels
posts so the mood still renders, marked as such in the job log.
"""
from __future__ import annotations

import logging
import re
from pathlib import Path

from .voices import Post, VoiceVerdict
from .xai import parse_json, render

log = logging.getLogger(__name__)
STANCES = ("positive", "mixed", "skeptical", "neutral")
PROMPT = Path(__file__).parent / "prompts" / "stance.md"
MAX_POST_CHARS = 600

_POS = re.compile(r"\b(impressive|great|love|works (well|great)|faster|better|solid|recommend|useful|excited|"
                  r"nice|beats|outperforms|huge win|finally)\b", re.I)
_NEG = re.compile(r"\b(overhyped|hype|doubt|skeptical|worse|broken|fails?|failed|slower|misleading|cherry[- ]picked|"
                  r"bug(gy|s)?|regress\w*|disappoint\w*|not convinced|concern\w*|marketing)\b", re.I)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s%.$-]", " ", s.lower())).strip()


def quote_ok(quote: str, text: str) -> bool:
    q = _norm(quote)
    return len(q.split()) >= 3 and q in _norm(text)


def lexicon_stance(text: str) -> tuple[str, str]:
    pos, neg = _POS.search(text), _NEG.search(text)
    if pos and neg:
        return "mixed", ""
    if pos:
        return "positive", ""
    if neg:
        return "skeptical", ""
    return "neutral", ""


def label(llm, topic: str, one_liner: str | None, posts: list[Post]) -> list[tuple[str | None, str | None]] | None:
    """(stance, quote) per post, in order. stance None means the label was dropped.
    None when the LLM call itself failed, so the caller can fall back for the rest of the run."""
    if not posts:
        return []
    if not (llm and llm.enabled):
        return lexicon(posts)
    numbered = "\n\n".join(f"[{i}] {p.text[:MAX_POST_CHARS]}" for i, p in enumerate(posts, 1))
    prompt = render(PROMPT.read_text(), topic=topic, one_liner=one_liner or "", posts=numbered)
    out: list[tuple[str | None, str | None]] = [(None, None)] * len(posts)
    try:
        reply = llm.respond(prompt, max_output_tokens=8000).text
    except Exception as exc:  # rate-limited or down
        log.warning("stance labels failed for %s: %s", topic, exc)
        return None
    try:
        data = parse_json(reply)
    except ValueError as exc:  # a bad reply drops this topic's labels only
        log.warning("stance labels unreadable for %s: %s", topic, exc)
        return out
    rows = data.get("labels") if isinstance(data, dict) else None
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        try:
            n, stance, quote = int(row.get("n")), row.get("stance"), (row.get("quote") or "").strip()
        except (TypeError, ValueError, AttributeError):
            continue
        if not 1 <= n <= len(posts) or stance not in STANCES:
            continue
        if stance == "neutral" and not quote:
            out[n - 1] = ("neutral", None)
        elif quote_ok(quote, posts[n - 1].text):
            out[n - 1] = (stance, quote)
    return out


def lexicon(posts: list[Post]) -> list[tuple[str, str]]:
    return [lexicon_stance(p.text) for p in posts]


def mood(rows: list[tuple[float, str | None]]) -> dict[str, float]:
    """Credibility-weighted share of each stance among labelled posts. Neutral posts count, so a
    topic with mostly news reads as calm rather than as strongly positive."""
    totals = {s: 0.0 for s in STANCES}
    for cred, stance in rows:
        if stance in totals:
            totals[stance] += max(cred, 0.05)
    total = sum(totals.values())
    return {s: round(v / total, 3) if total else 0.0 for s, v in totals.items()}


def score(m: dict[str, float]) -> int:
    """-100..100 mood score for sorting and the mood chip: positive minus skeptical, mixed half-counts."""
    opinion = m["positive"] + m["skeptical"] + m["mixed"]
    if not opinion:
        return 0
    return round(100 * (m["positive"] - m["skeptical"]) / opinion)


def best_pair(kept: list[tuple[Post, VoiceVerdict, str | None]]):
    """The most credible positive post and the most credible skeptical one, for the feed card."""
    def top(stance):
        c = [k for k in kept if k[2] == stance]
        return max(c, key=lambda k: (k[1].credibility, k[0].likes + k[0].reposts), default=None)
    return top("positive"), top("skeptical")
