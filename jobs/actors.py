"""Who the news is from and who it is about, for the importance score (jobs/importance.py).

First-party means the origin is the company's own announcement channel: its newsroom, blog, docs or
official X account, or a repo/model in its GitHub or Hugging Face org. A story *about* a company (a
rumour, a lawsuit, a CEO feud, a product people are arguing about) is not first-party; it is matched
by company, product or person name instead (`subjects`).

Tier 1: companies whose moves change what most developers use or pay for. Tier 2: well-known labs,
chip makers and developer platforms. Keep the lists reviewed; add an entry with a link to the
company's own site in the PR description.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse


@dataclass(frozen=True)
class Actor:
    name: str
    tier: int
    domains: tuple[str, ...] = ()        # announcement hosts (a host and its subdomains), optional path prefix
    handles: tuple[str, ...] = ()        # official company X accounts (not personal ones)
    orgs: tuple[str, ...] = ()           # GitHub / Hugging Face orgs
    aliases: tuple[str, ...] = ()        # names, products and people; "re:" prefix = a regex


ACTORS: tuple[Actor, ...] = (
    Actor("OpenAI", 1, ("openai.com", "openai.github.io"), ("openai", "openaidevs"), ("openai",),
          ("OpenAI", "ChatGPT", "Sora", "DALL-E", "Sam Altman", "Greg Brockman", r"re:GPT-\d[\w.]*(?:-\w+)*",
           r"re:o[1-9](-mini|-pro)?", r"re:Codex(?! (Seraph|Alimentarius))")),
    Actor("Anthropic", 1, ("anthropic.com", "claude.com"), ("anthropicai", "claudeai"), ("anthropics",),
          ("Anthropic", "Dario Amodei", r"re:Claude(?! (Shannon|Monet|Debussy))")),
    Actor("Google", 1, ("blog.google", "deepmind.google", "deepmind.com", "research.google", "ai.google", "ai.google.dev",
                        "developers.googleblog.com", "cloud.google.com", "developers.google.com",
                        "android-developers.googleblog.com", "storage.googleapis.com/deepmind-media"),
          ("googledeepmind", "googleai", "google", "googlecloud"), ("google", "google-deepmind", "google-research"),
          ("Google", "DeepMind", "Gemma", "NotebookLM", "Veo", "Sundar Pichai", "Demis Hassabis", "Waymo",
           "YouTube", "Android", "Gmail", "Chromebook", r"re:(Google )?Chrome(?! (plating|finish|yellow))",
           r"re:Gemini(?! (protocol|capsule|[Ss]eason|[Hh]oroscope|[Ss]ign))")),
    Actor("Meta", 1, ("ai.meta.com", "about.fb.com", "engineering.fb.com", "llama.com", "about.meta.com"),
          ("aiatmeta", "metaai", "meta"), ("facebookresearch", "meta-llama"),
          ("Mark Zuckerberg", "Zuckerberg", "Yann LeCun", "Instagram", "WhatsApp", "Threads app",
           r"re:Llama(?=[ -]?\d|\.cpp| Stack| (models?|family|weights)\b)",
           r"re:Meta(?! ([Ll]earning|[Aa]nalysis|[Dd]ata|[Pp]rogramming|[Pp]rompting))")),
    Actor("Microsoft", 1, ("blogs.microsoft.com", "news.microsoft.com", "azure.microsoft.com", "devblogs.microsoft.com",
                           "microsoft.ai"),
          ("microsoft", "msftresearch", "azure"), ("microsoft", "azure"),
          ("Microsoft", "Satya Nadella", "Mustafa Suleyman", r"re:Windows(?= (\d+|Server|Copilot|Recall|[Uu]pdates?|Defender|Insider|on Arm|(?i:vulnerabilit(y|ies)|flaws?|zero-days?|exploits?|bugs?|patch(es)?|security))\b)", "GitHub Copilot", "Microsoft Copilot",
           r"re:Copilot(\+| (Chat|agent|Studio|Pro|PCs?|Vision)\b)", r"re:Azure(?! ([Ss]ky|[Bb]lue|[Ll]ane|[Cc]oast))")),
    Actor("Apple", 1, ("apple.com/newsroom", "machinelearning.apple.com", "developer.apple.com", "security.apple.com"),
          ("apple",), ("apple",), ("iPhone", "iPad", "Siri", "Tim Cook", "macOS", "iOS", "Vision Pro", "WWDC", r"re:MacBook\w*", r"re:Mac(?= (mini|Pro|Studio)\b)",
           r"re:(?<!Big )Apple(?! ([Pp]ie|[Cc]ider|[Jj]uice|[Tt]rees?|[Ss]auce)\b)")),
    Actor("Nvidia", 1, ("blogs.nvidia.com", "nvidianews.nvidia.com", "developer.nvidia.com", "research.nvidia.com"),
          ("nvidia", "nvidiaai"), ("nvidia",),
          ("Nvidia", "NVIDIA", "Jensen Huang", "CUDA", "GeForce", r"re:[HAB]\d00s?(?= (GPUs?|chips?|prices?|clusters?|servers?|exports?)\b|s\b)", r"re:GB\d00", r"re:RTX ?\d+",
           r"re:Blackwell(?!'s)", r"re:Vera Rubin(?! Observatory)", r"re:Rubin (GPUs?|CPX|Ultra|platform)")),
    Actor("Amazon", 1, ("aboutamazon.com", "aws.amazon.com", "amazon.science"), ("awscloud", "amazon"), ("aws", "amazon"),
          ("AWS", "Andy Jassy", "Alexa", r"re:Amazon(?! (rainforest|river|basin))")),
    Actor("xAI", 1, ("x.ai",), ("xai",), ("xai-org",), ("xAI", "Elon Musk", r"re:Grok(?! the)")),
    Actor("Mistral", 2, ("mistral.ai",), ("mistralai",), ("mistralai",), ("Mistral",)),
    Actor("DeepSeek", 2, ("deepseek.com",), ("deepseek_ai",), ("deepseek-ai",), ("DeepSeek",)),
    Actor("Alibaba", 2, ("qwen.ai", "qwenlm.github.io", "alibabacloud.com"), ("alibaba_qwen",), ("QwenLM", "Qwen"),
          ("Qwen", "Alibaba")),
    Actor("Moonshot", 2, ("moonshot.ai", "kimi.com"), ("kimi_moonshot",), ("moonshotai",), ("Moonshot AI", "Kimi")),
    Actor("Zhipu", 2, ("z.ai", "zhipuai.cn"), ("zai_org",), ("zai-org", "THUDM"), ("Zhipu", r"re:GLM-\d")),
    Actor("ByteDance", 2, ("seed.bytedance.com",), (), ("ByteDance-Seed", "bytedance"), ("ByteDance", "TikTok")),
    Actor("Hugging Face", 2, ("huggingface.co",), ("huggingface",), ("huggingface",), ("Hugging Face",)),
    Actor("GitHub", 2, ("github.blog",), ("github",), ("github",), ("GitHub",)),
    Actor("AMD", 2, ("amd.com",), ("amd",), ("ROCm",), ("AMD", "Lisa Su")),
    Actor("Intel", 2, ("intel.com",), ("intel",), ("intel",), (r"re:Intel(?! (?i:feeds?|reports?|community|team))",)),
    Actor("Qualcomm", 2, ("qualcomm.com",), ("qualcomm",), (), ("Qualcomm", "Snapdragon")),
    Actor("Broadcom", 2, ("broadcom.com",), (), (), ("Broadcom", "VMware")),
    Actor("TSMC", 2, ("tsmc.com",), (), (), ("TSMC",)),
    Actor("Samsung", 2, ("news.samsung.com", "semiconductor.samsung.com"), (), (), ("Samsung",)),
    Actor("Huawei", 2, ("huawei.com",), (), (), ("Huawei",)),
    Actor("Tesla", 2, ("tesla.com",), ("tesla",), (), (r"re:(?<!Nikola )Tesla(?! (coil|unit))",)),
    Actor("Oracle", 2, ("oracle.com",), (), (), (r"re:(?<!Test )(?<!The )Oracle(?! ([Pp]roblem|[Dd]esign|[Pp]attern|[Mm]achines?))", "Larry Ellison")),
    Actor("Cloudflare", 2, ("blog.cloudflare.com",), ("cloudflare",), ("cloudflare",), ("Cloudflare",)),
    Actor("IBM", 2, ("research.ibm.com", "newsroom.ibm.com"), ("ibm",), ("ibm", "ibm-granite"), ("IBM",)),
    Actor("Salesforce", 2, ("salesforce.com",), (), (), ("Salesforce", "Marc Benioff")),
    Actor("Adobe", 2, ("blog.adobe.com", "news.adobe.com"), (), (), ("Adobe",)),
    Actor("Perplexity", 2, ("perplexity.ai",), ("perplexity_ai",), (), (r"re:Perplexity(?! (score|of|scores))",)),
    Actor("Cohere", 2, ("cohere.com",), ("cohere",), ("cohere-ai",), ("Cohere",)),
    Actor("Cursor", 2, ("cursor.com",), ("cursor_ai",), (), ("Anysphere", r"re:Cursor (IDE|editor|AI|agent)")),
    Actor("Thinking Machines", 2, ("thinkingmachines.ai",), (), (), ("Thinking Machines Lab", "Mira Murati")),
    Actor("SSI", 2, ("ssi.inc",), (), (), ("Safe Superintelligence", "Ilya Sutskever")),
)

_X_HOSTS = {"x.com", "twitter.com"}
# User content on company hosts: shares, forums, store listings, personal docs and notebooks.
_NOT_ANNOUNCEMENT = re.compile(r"^/(share|public|c|g|chat|t|u|users?|apps?|store|search)(/|$)", re.I)
_USER_SUBDOMAINS = ("community.", "forum.", "forums.", "apps.", "play.", "docs.google.", "sites.", "colab.",
                    "support.", "help.", "status.", "chat.")
_GH_NOT_RELEASE = {"issues", "pull", "pulls", "discussions", "commit", "commits", "blob", "tree", "wiki", "actions"}


def _parts(url: str) -> tuple[str, list[str]]:
    try:
        u = urlparse(url)
        host = (u.hostname or "").lower()
    except ValueError:
        return "", []
    return (host[4:] if host.startswith("www.") else host), [p for p in u.path.split("/") if p]


def _domain_match(host: str, path: list[str], domain: str) -> bool:
    dhost, _, dpath = domain.partition("/")
    if not (host == dhost or host.endswith("." + dhost)):
        return False
    return not dpath or "/".join(path).lower().startswith(dpath.lower())


def is_code_url(url: str) -> bool:
    """A repo or model page (code shipped), as opposed to a newsroom post or an official X post."""
    host, path = _parts(url)
    return host == "github.com" or (host == "huggingface.co" and bool(path) and path[0] not in ("blog", "docs", "changelog", "learn"))


def owner_of_url(url: str) -> Actor | None:
    """The actor whose own announcement channel this URL is, if any."""
    host, path = _parts(url)
    if not host:
        return None
    if host in _X_HOSTS:
        handle = path[0].lower() if path else ""
        return next((a for a in ACTORS if handle in a.handles), None)
    if is_code_url(url):
        if host == "github.com" and len(path) > 2 and path[2] in _GH_NOT_RELEASE:
            return None                     # a bug report or a file is not an announcement
        org = path[0].lower() if path else ""
        return next((a for a in ACTORS if org in (o.lower() for o in a.orgs)), None)
    if host == "huggingface.co" and path and path[0] == "blog" and len(path) != 2:
        return None                         # /blog/<user>/<slug> is a community post
    if host.startswith(_USER_SUBDOMAINS) or _NOT_ANNOUNCEMENT.match("/" + "/".join(path)):
        return None
    # Most specific domain wins (deepmind.google before google, apple.com/newsroom before anything shorter).
    best: tuple[int, Actor] | None = None
    for a in ACTORS:
        for d in a.domains:
            if _domain_match(host, path, d) and (best is None or len(d) > best[0]):
                best = (len(d), a)
    return best[1] if best else None


def first_party(urls: list[str]) -> tuple[Actor | None, bool]:
    """(highest-tier actor publishing any of these URLs on its own channel, whether that actor announced
    it in a newsroom/blog/official post rather than only pushing a repo or model)."""
    owners = [(a, not is_code_url(u)) for u in urls if u and (a := owner_of_url(u))]
    if not owners:
        return None, False
    best = min(owners, key=lambda o: (o[0].tier, not o[1]))[0]
    return best, any(a is best and announced for a, announced in owners)


def _alias_rx(alias: str) -> str:
    return alias[3:] if alias.startswith("re:") else re.escape(alias)


# A name may carry a version ("GPT-4o", "Qwen3", "DeepSeek-R1", "Llama-3.1-8B") but not a word glued on with
# a hyphen ("meta-learning", "Perplexity-based").
_ALIAS_RE = [(a, re.compile(r"(?<![\w/-])(?:" + "|".join(_alias_rx(x) for x in a.aliases) + r")(?![A-Za-z_]|-[a-z]{3,})"))
             for a in ACTORS if a.aliases]


def subjects(text: str) -> list[Actor]:
    """Actors a story is about, by company, product or person name. Case-sensitive, and names glued to
    a hyphen don't count ('meta-learning', 'Cursor-based', 'Perplexity-based'). Earliest mention first
    (the story's subject usually leads), then higher tier."""
    text = text or ""
    hits = []
    for a, rx in _ALIAS_RE:
        m = rx.search(text)
        if m:
            hits.append((a.tier, m.start(), a))
    return [a for _, _, a in sorted(hits, key=lambda h: (h[1], h[0]))]
