"""Topic names, one-liners and categories.

The default namer is rule-based and free: it prefers the primary source's own
name (repo, model, paper title) and falls back to the best discussion title.
The LLM namer (llm_naming.py, prompt in prompts/name_topic.md) runs after each trends job and
replaces these names for visible topics; this module stays the fallback when there is no key.
"""
from __future__ import annotations

import re

from .models import Item

_PREFIX = re.compile(r"^\s*(show hn|launch hn|ask hn|tell hn)\s*:\s*|^\s*\[[a-z]{1,3}\]\s*", re.I)
_KIND_PRIORITY = {"github": 0, "hf_model": 1, "hf_paper": 2, "arxiv": 3, "hn": 4, "reddit": 5, "rss": 6, "news": 7}

_DRAMA = re.compile(r"\b(lawsuit|sues?|sued|fired|resign\w*|controvers\w*|leak\w*|banned|ban|scandal|"
                    r"drama|accus\w*|backlash|outrage|apolog\w*|copyright|layoffs?)\b", re.I)
_COMPANY = re.compile(r"\b(raises?|raised|funding|acquir\w*|acquisition|valuation|ipo|revenue|"
                      r"partnership|deal|series [a-f]|invest\w*|earnings|ceo|startup)\b", re.I)
_MODEL = re.compile(r"\b(model|weights|open-weights?|checkpoint|\d+(\.\d+)?b\b|llm|gpt-?\d|"
                    r"llama|qwen|mistral|gemma|deepseek|claude|gemini|grok|phi-?\d)\b", re.I)
_RESEARCH = re.compile(r"\b(paper|arxiv|study|research|\[r\]|benchmark|we propose|theorem)\b", re.I)


def clean_title(title: str, max_len: int = 70) -> str:
    t = _PREFIX.sub("", title or "").strip().strip('"').strip()
    if len(t) <= max_len:
        return t
    cut = t[:max_len].rsplit(" ", 1)[0]
    return cut.rstrip(",;:-–— ") + "…"


def _paper_name(title: str) -> tuple[str, str | None]:
    title = " ".join((title or "").split())
    if ":" in title:
        head, tail = title.split(":", 1)
        if 2 <= len(head) <= 40:
            return head.strip(), tail.strip()
    return clean_title(title), None


def _first_sentence(text: str | None, max_len: int = 160) -> str | None:
    if not text:
        return None
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("http")]
    if not lines:
        return None
    s = re.split(r"(?<=[.!?])\s", lines[0].strip(), maxsplit=1)[0]
    return clean_title(s, max_len)


def _pretty_repo(name: str) -> str:
    return name.split("/")[-1]


def name_topic(items: list[Item], norm: dict[tuple[str, str], float]) -> tuple[str, str | None]:
    ranked = sorted(items, key=lambda it: (_KIND_PRIORITY.get(it.kind, 9), -norm.get(it.key, 0)))
    lead = ranked[0]
    discussions = sorted((it for it in items if it.kind in ("hn", "reddit")),
                         key=lambda it: -norm.get(it.key, 0))
    discussion_title = clean_title(discussions[0].title, 140) if discussions else None

    if lead.kind == "github":
        return _pretty_repo(lead.external_id), _first_sentence(lead.body) or discussion_title
    if lead.kind == "hf_model":
        papers = [it for it in items if it.kind in ("hf_paper", "arxiv") and it.title]
        paper_title = clean_title(papers[0].title, 140) if papers else None
        return _pretty_repo(lead.title or lead.external_id), (
            discussion_title or paper_title or _first_sentence(lead.body))
    if lead.kind in ("hf_paper", "arxiv"):
        name, tail = _paper_name(lead.title or "")
        return name, tail or discussion_title or _first_sentence(lead.body)
    one_liner = None
    others = [clean_title(it.title, 140) for it in ranked[1:] if it.title]
    if others:
        one_liner = others[0]
    return clean_title(lead.title or lead.external_id), one_liner or _first_sentence(lead.body)


def categorize(items: list[Item], name: str, one_liner: str | None) -> str:
    text = " ".join([name, one_liner or ""] + [it.title or "" for it in items if it.source not in ("x", "bsky")])
    kinds = {it.kind for it in items}
    if _DRAMA.search(text):
        return "Drama"
    if _COMPANY.search(text) and not kinds & {"github", "hf_model"}:
        return "Companies"
    if "hf_model" in kinds or (_MODEL.search(text) and "github" not in kinds):
        return "Models"
    if "github" in kinds:
        return "Tools"
    if kinds & {"arxiv", "hf_paper"} or _RESEARCH.search(text):
        return "Research"
    return "Tools"


def slugify(name: str, taken: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60].strip("-") or "topic"
    slug, n = base, 2
    while slug in taken:
        slug = f"{base}-{n}"
        n += 1
    taken.add(slug)
    return slug


# Free, rule-based interest tags so "For you" works before (or without) the LLM explainer.
# The explainer's tags replace these once it runs.
_INTERESTS = {
    "python": r"\bpython|pytorch|jax\b|numpy|pip install|\.py\b|jupyter",
    "llm-apps": r"\bllms?\b|\bagents?\b|agentic|\brag\b|chatbot|prompt|assistant|mcp\b|tool[- ]use|copilot|coding",
    "computer-vision": r"\bimage|\bvideo|vision|visual|segment|detection|3d\b|diffusion|render|camera|pixel|depth",
    "robotics": r"robot|embodied|manipulat|locomotion|driving|autonomous|\bvla\b|world action",
    "mobile": r"\bmobile|android|\bios\b|on-device|edge device|phone|smartphone",
    "infra": r"\bgpus?\b|cuda|kernel|inference|serving|quantiz|kv[- ]cache|memory|\bssd\b|throughput|latency|"
             r"distributed|cluster|training system|compiler|offload",
    "startups": r"startup|funding|raises|series [abc]|launch hn|yc\b|founder|acquisition|valuation",
    "policy": r"policy|regulat|\blaw\b|safety|copyright|lawsuit|government|\beu\b|ban\b|alignment",
}
_INTEREST_RE = {k: re.compile(v, re.I) for k, v in _INTERESTS.items()}


def guess_interests(items: list[Item], category: str | None, name: str = "", one_liner: str | None = None) -> list[str]:
    text = " ".join([name, one_liner or ""] + [f"{it.title or ''} {(it.body or '')[:300]}" for it in items])
    tags = [k for k, rx in _INTEREST_RE.items() if rx.search(text)]
    if category == "Research" or any(it.kind in ("arxiv", "hf_paper") for it in items):
        tags.append("research")
    if any(it.kind == "github" for it in items) and "python" not in tags and re.search(r"\bpython\b", text, re.I):
        tags.append("python")
    return sorted(set(tags))
