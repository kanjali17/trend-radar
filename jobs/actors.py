"""Who the news is from and who it is about, for the importance score (jobs/importance.py).

First-party means the origin is the company's own channel: its website or blog, its official X
account, its GitHub or Hugging Face org. A story *about* a company (a rumour, a lawsuit, a CEO feud)
is not first-party; it is matched by name, person or product instead (`subjects`).

Tier 1: companies whose moves change what most developers use or pay for. Tier 2: well-known labs,
chip makers and developer platforms. Keep the lists short and reviewed; add an entry with a link to
the company's own site in the PR description.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urlparse


@dataclass(frozen=True)
class Actor:
    name: str
    tier: int
    domains: tuple[str, ...] = ()
    handles: tuple[str, ...] = ()        # X accounts
    orgs: tuple[str, ...] = ()           # GitHub / Hugging Face orgs
    aliases: tuple[str, ...] = field(default=())   # people and products that mean this company


ACTORS: tuple[Actor, ...] = (
    Actor("OpenAI", 1, ("openai.com", "chatgpt.com"), ("openai", "openaidevs", "sama"), ("openai",),
          ("OpenAI", "ChatGPT", "Sora", "Sam Altman", "Codex")),
    Actor("Anthropic", 1, ("anthropic.com", "claude.ai", "claude.com"), ("anthropicai",), ("anthropics",),
          ("Anthropic", "Claude", "Dario Amodei")),
    Actor("Google", 1, ("blog.google", "deepmind.google", "deepmind.com", "research.google", "ai.google.dev",
                        "developers.googleblog.com", "googleblog.com", "google.com"),
          ("googledeepmind", "googleai", "google", "sundarpichai"), ("google", "google-deepmind", "google-research"),
          ("Google", "DeepMind", "Gemini", "Gemma", "Sundar Pichai", "Demis Hassabis", "Waymo")),
    Actor("Meta", 1, ("ai.meta.com", "about.fb.com", "meta.com", "engineering.fb.com"), ("aiatmeta", "metaai", "meta"),
          ("facebookresearch", "meta-llama"), ("Meta", "Llama", "Mark Zuckerberg", "Zuckerberg")),
    Actor("Microsoft", 1, ("microsoft.com", "blogs.microsoft.com", "news.microsoft.com", "azure.microsoft.com"),
          ("microsoft", "satyanadella"), ("microsoft", "azure"), ("Microsoft", "Copilot", "Satya Nadella", "Azure")),
    Actor("Apple", 1, ("apple.com", "machinelearning.apple.com"), ("apple", "tim_cook"), ("apple",),
          ("Apple", "iPhone", "Siri", "Tim Cook", "macOS", "Vision Pro")),
    Actor("Nvidia", 1, ("nvidia.com", "blogs.nvidia.com", "nvidianews.nvidia.com", "developer.nvidia.com"),
          ("nvidia", "nvidiaai"), ("nvidia", "NVIDIA"), ("Nvidia", "Jensen Huang", "CUDA", "Blackwell", "Rubin")),
    Actor("Amazon", 1, ("aboutamazon.com", "aws.amazon.com", "amazon.science"), ("awscloud", "amazon"), ("aws", "amazon"),
          ("Amazon", "AWS", "Andy Jassy", "Alexa")),
    Actor("xAI", 1, ("x.ai",), ("xai", "elonmusk"), ("xai-org",), ("xAI", "Grok", "Elon Musk")),
    Actor("Mistral", 2, ("mistral.ai",), ("mistralai",), ("mistralai",), ("Mistral",)),
    Actor("DeepSeek", 2, ("deepseek.com",), ("deepseek_ai",), ("deepseek-ai",), ("DeepSeek",)),
    Actor("Alibaba", 2, ("qwen.ai", "qwenlm.github.io", "alibabacloud.com"), ("alibaba_qwen",), ("QwenLM", "Qwen"),
          ("Qwen", "Alibaba")),
    Actor("Hugging Face", 2, ("huggingface.co",), ("huggingface",), ("huggingface",), ("Hugging Face",)),
    Actor("GitHub", 2, ("github.blog",), ("github",), ("github",), ("GitHub",)),
    Actor("AMD", 2, ("amd.com",), ("amd",), ("ROCm",), ("AMD", "Lisa Su")),
    Actor("Intel", 2, ("intel.com",), ("intel",), ("intel",), ("Intel",)),
    Actor("TSMC", 2, ("tsmc.com",), (), (), ("TSMC",)),
    Actor("Tesla", 2, ("tesla.com",), ("tesla",), (), ("Tesla", "SpaceX", "Starlink")),
    Actor("Perplexity", 2, ("perplexity.ai",), ("perplexity_ai",), (), ("Perplexity",)),
    Actor("Cohere", 2, ("cohere.com",), ("cohere",), ("cohere-ai",), ("Cohere",)),
    Actor("Cursor", 2, ("cursor.com",), ("cursor_ai",), (), ("Cursor", "Anysphere")),
    Actor("Samsung", 2, ("samsung.com", "news.samsung.com"), (), (), ("Samsung",)),
)

# Hosts that carry many companies' pages: matched by org in the path, never by domain.
_ORG_HOSTS = {"github.com", "huggingface.co"}
_X_HOSTS = {"x.com", "twitter.com"}


def _host(url: str) -> str:
    try:
        h = (urlparse(url).hostname or "").lower()
    except ValueError:
        return ""
    return h[4:] if h.startswith("www.") else h


def _domain_match(host: str, domain: str) -> bool:
    return host == domain or host.endswith("." + domain)


def owner_of_url(url: str) -> Actor | None:
    """The actor whose own channel this URL is, if any."""
    host = _host(url)
    if not host:
        return None
    path = [p for p in urlparse(url).path.split("/") if p]
    if host in _X_HOSTS:
        handle = path[0].lower() if path else ""
        return next((a for a in ACTORS if handle in a.handles), None)
    if host in _ORG_HOSTS:
        org = path[0].lower() if path else ""
        hit = next((a for a in ACTORS if org in (o.lower() for o in a.orgs)), None)
        if hit or host != "huggingface.co":
            return hit
    # Most specific domain wins (deepmind.google before google.com).
    best: tuple[int, Actor] | None = None
    for a in ACTORS:
        for d in a.domains:
            if _domain_match(host, d) and (best is None or len(d) > best[0]):
                best = (len(d), a)
    if best and host == "huggingface.co" and path and path[0] not in ("blog", "docs", "changelog", "learn"):
        return None            # a model page on huggingface.co belongs to its org, not to Hugging Face
    return best[1] if best else None


def first_party(urls: list[str]) -> Actor | None:
    """The highest-tier actor publishing any of these URLs on its own channel."""
    owners = [a for u in urls if (a := owner_of_url(u))]
    return min(owners, key=lambda a: a.tier) if owners else None


_ALIAS_RE = [(a, re.compile(r"(?<![\w-])(" + "|".join(re.escape(x) for x in a.aliases) + r")(?![\w])"))
             for a in ACTORS if a.aliases]


def subjects(text: str) -> list[Actor]:
    """Actors a story is about, by company, product or person name (case-sensitive, so 'apple pie'
    and 'meta-analysis' don't count). Highest tier first."""
    text = text or ""
    hits = [a for a, rx in _ALIAS_RE if rx.search(text)]
    return sorted(hits, key=lambda a: a.tier)
