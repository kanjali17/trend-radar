"""Canonical link keys.

Two items that point at the same GitHub repo, arXiv paper or Hugging Face model
are about the same thing, whatever their wording. Clustering merges them on these
keys before it looks at embeddings.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from .models import Item

_GH = re.compile(r"(?<![\w.-])(?:www\.)?github\.com/([A-Za-z0-9][\w.-]*)/([\w.-]+)", re.I)
_ARXIV = re.compile(
    r"(?:arxiv\.org/(?:abs|pdf|html)/|huggingface\.co/papers/|arxiv:\s?)(\d{4}\.\d{4,5})", re.I
)
_HF = re.compile(r"(?<![\w.-])(?:www\.)?huggingface\.co/([A-Za-z0-9][\w.-]*)/([\w.-]+)", re.I)

_GH_RESERVED = {
    "orgs", "sponsors", "features", "topics", "settings", "marketplace", "about",
    "collections", "trending", "login", "join", "explore", "enterprise", "pricing", "apps",
}
_HF_RESERVED = {"papers", "datasets", "spaces", "docs", "blog", "learn", "join", "login", "api", "models", "collections", "posts", "chat", "settings", "organizations", "tasks"}


def _clean_repo(name: str) -> str:
    name = name.split("#")[0].split("?")[0]
    if name.endswith(".git"):
        name = name[:-4]
    return name.rstrip(".").lower()


_QUANT_SUFFIX = re.compile(r"(-(gguf|awq|gptq|mlx|fp8|fp16|bf16|int4|int8|4bit|8bit|exl2|onnx|nvfp4|w4a16)[\w.-]*)+$", re.I)
_GENERIC_NAMES = {"paper", "papers", "model", "models", "agent", "agents", "demo", "website", "dotfiles",
                  "project", "projects", "survey", "benchmark", "dataset", "toolkit", "framework"}


def name_key(name: str | None, owner: str | None = None) -> str | None:
    """A project's short name (repo name, model name, paper title head) as a link key.

    Lets `PramaLLC/BEN3` on GitHub meet `PramaLLC/BEN3` on HF, and the paper
    "MiniMax-M4: Scaling..." meet the repo `MiniMax-AI/MiniMax-M4`. Quantized
    re-uploads (`-GGUF`, `-AWQ`, ...) map to their base model.

    Plain dictionary-like names ("mirage", "loopmap") collide across unrelated
    projects, so they only link when the owners also start alike
    (facebook/loopmap on HF and facebookresearch/loopmap on GitHub).
    """
    if not name:
        return None
    n = _QUANT_SUFFIX.sub("", name.strip()).lower()
    n = re.sub(r"[\s_]+", "-", n)
    short = len(n) < 5 and not (len(n) == 4 and re.search(r"\d", n) and re.search(r"[a-z]", n))
    if short or n in _GENERIC_NAMES or n.startswith("awesome"):
        return None
    if re.fullmatch(r"[a-z]+", n):
        return f"name:{n}@{owner.lower()[:4]}" if owner else None
    return f"name:{n}"


def _owner(item: Item) -> str | None:
    if item.kind in ("github", "hf_model"):
        full = item.title or item.external_id.removeprefix("model:")
        return full.split("/")[0] if "/" in full else None
    return None


def _short_name(item: Item) -> str | None:
    if item.kind in ("github", "hf_model"):
        return (item.title or item.external_id).split("/")[-1]
    if item.kind in ("arxiv", "hf_paper") and item.title and ":" in item.title:
        head = item.title.split(":", 1)[0].strip()
        return head if len(head) <= 40 and " " not in head.strip() else None
    return None


# Query parameters that only track where a click came from; every other parameter can name
# the page (youtube.com/watch?v=..., item.php?id=...), so it stays in the key.
_TRACKING = re.compile(r"^(utm_\w+|ref|ref_src|source|fbclid|gclid|s|t)$", re.I)


def url_key(url: str | None) -> str | None:
    """The page an item is about, so a lab's blog post meets the HN story that links to it.

    Scheme, `www.`, fragment, tracking parameters and trailing slash are dropped. Bare home
    pages are not keys (two stories linking to openai.com are not about the same thing), and
    neither are repo, paper or model links, which already get sharper gh:/arxiv:/hf: keys.
    """
    m = re.match(r"https?://(?:www\.)?([^/?#\s]+)(/[^?#\s]*)?(?:\?([^#\s]*))?", (url or "").strip(), re.I)
    if not m:
        return None
    host, path = m.group(1).lower(), (m.group(2) or "").rstrip("/")
    query = "&".join(sorted(p for p in (m.group(3) or "").split("&")
                            if p and not _TRACKING.match(p.split("=", 1)[0])))
    if not path and not query:
        return None
    if _GH.search(url) or _ARXIV.search(url) or any(o.lower() not in _HF_RESERVED for o, _ in _HF.findall(url)):
        return None
    return f"url:{host}{path}" + (f"?{query}" if query else "")


def host(url: str | None) -> str:
    """A URL's host without www. or a port; empty when the URL has none."""
    try:
        return (urlsplit(url or "").hostname or "").removeprefix("www.").rstrip(".")
    except ValueError:
        return ""


def first_external_link(item: Item) -> str | None:
    """The first link in an RSS item's text to another site that names a page.

    An aggregator (Techmeme) links its own permalink first, so links to the item's own host are
    skipped, and so are home pages and repo/paper links (no url_key).
    """
    own = host(item.url)
    for u in re.findall(r"https?://[^\s\"'<>)\]]+", item.body or ""):
        u = u.rstrip(".,;:")
        if host(u) and host(u) != own and url_key(u):
            return u
    return None


POST_SOURCES = ("x", "bsky")
_SELF_PROMO = re.compile(r"/(subscribe|newsletter|join|signup|sign-up|podcast)\b|substack\.com|beehiiv\.com|youtube\.com|youtu\.be", re.I)
_POST_HOSTS = {"", "t.co", "x.com", "twitter.com", "mobile.twitter.com", "bsky.app", "pic.x.com"}


def _outbound_urls(item: Item) -> list[str]:
    """The pages an item is about.

    HN and Reddit link posts carry the link on the body's first line. An RSS item is the page
    itself, plus the first link in its text (a link-blog entry about a launch links to it).
    """
    if item.source in ("rss", "news"):
        other = first_external_link(item)
        return [item.url] + ([other] if other else [])
    if item.source in POST_SOURCES:
        # A post's expanded links follow its text; t.co shorteners and links back to the network say nothing.
        urls = (u.rstrip(".,;:") for u in re.findall(r"https?://[^\s\"'<>)\]]+", item.body or ""))
        return [u for u in dict.fromkeys(urls) if host(u) not in _POST_HOSTS]
    if item.source in ("hn", "reddit") and item.body:
        first = item.body.split("\n", 1)[0].strip()
        return [first] if first.startswith("http") else []
    return []


# A versioned product name at the head of a company's own launch post: "Lyria 4: Evolving music...",
# "Introducing Lyria 4 in Google Flow Music", "Meet Gemini 3.5 Pro", "GPT-6.3 Astra".
_LAUNCH_HEAD = re.compile(r"^(?P<verb>(?i:introducing|announcing|meet|say hello to)\s+)?"
                          r"(?P<name>[A-Z]\w*(?:[ -][A-Z]\w*)?)[ -]v?(?P<version>\d+(?:\.\d+)*)(?![\w.])"
                          r"(?P<suffix>\s+[A-Z][a-z]\w*)?(?P<rest>.*)$")
# Without a launch verb, the product must be the whole headline's subject: "Lyria 4: ...", "Lyria 4",
# "Lyria 4 is here". "Gemini 3 helps students study" is a post about the product, not its launch.
_LAUNCH_TAIL = re.compile(r"^\s*(?::|$|\s+(?:is|are)\s+(?:here|now|available|out)\b|\s+now available\b)")
_NOT_PRODUCT = re.compile(r"^(the|our|q[1-4]|fy|january|february|march|april|may|june|july|august|september|"
                          r"october|november|december|week|day|year|part|chapter|episode|season)$", re.I)


def product_key(item: Item) -> str | None:
    """A company's own post launching a versioned product, keyed by company and product.

    One launch often comes as several posts on the same company's blogs (Google posted Lyria 4 on
    blog.google twice and on deepmind.google); their wording differs too much for embeddings.
    Only first-party posts get this key, so coverage and roundups can't bridge unrelated topics."""
    if item.source not in ("rss", "news") or not item.title:
        return None
    from .actors import owner_of_url      # actors is heavier; links stays importable on its own
    owner = owner_of_url(item.url)
    m = _LAUNCH_HEAD.match(item.title.strip())
    if not owner or not m or not (m["verb"] or _LAUNCH_TAIL.match(m["rest"])):
        return None
    if _NOT_PRODUCT.match(m["name"].split()[0].split("-")[0]) or re.fullmatch(r"(19|20)\d\d", m["version"]):
        return None                     # dates, quarters and series parts, not products
    name = re.sub(r"[\s_-]+", "-", m["name"].lower())
    suffix = f"-{m['suffix'].strip().lower()}" if m["suffix"] else ""      # Gemini 3.5 Pro vs Flash
    return f"product:{owner.name.lower()}:{name}-{m['version']}{suffix}"


def keys_for(item: Item) -> set[str]:
    keys: set[str] = set()
    pk = product_key(item)
    if pk:
        keys.add(pk)
    if item.source == "github":
        keys.add(f"gh:{item.external_id.lower()}")
    elif item.source == "arxiv":
        keys.add(f"arxiv:{item.external_id.split('v')[0]}")
    elif item.kind == "hf_paper":
        keys.add(f"arxiv:{item.external_id.removeprefix('paper:')}")
    elif item.kind == "hf_model":
        keys.add(f"hf:{item.external_id.removeprefix('model:').lower()}")

    keys.update(k for k in map(url_key, _outbound_urls(item)) if k)

    nk = name_key(_short_name(item), _owner(item))
    if nk:
        keys.add(nk)

    text = f"{item.url or ''} {(item.body or '')[:3000]}"
    for owner, repo in _GH.findall(text):
        if owner.lower() not in _GH_RESERVED and repo:
            keys.add(f"gh:{owner.lower()}/{_clean_repo(repo)}")
    for arxiv_id in _ARXIV.findall(text):
        keys.add(f"arxiv:{arxiv_id}")
    for owner, name in _HF.findall(text):
        if owner.lower() not in _HF_RESERVED:
            keys.add(f"hf:{owner.lower()}/{_clean_repo(name)}")
    if item.source in POST_SOURCES:
        # A social post that links several things (a roundup) would bridge unrelated topics, and a
        # creator's own subscribe link recurs on every post. Posts join by one link or by meaning.
        keys = {k for k in keys if not _SELF_PROMO.search(k)}
        if len(keys) != 1:
            return set()
    return keys
