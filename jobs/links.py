"""Canonical link keys.

Two items that point at the same GitHub repo, arXiv paper or Hugging Face model
are about the same thing, whatever their wording. Clustering merges them on these
keys before it looks at embeddings.
"""
from __future__ import annotations

import re

from .models import Item

_GH = re.compile(r"github\.com/([A-Za-z0-9][\w.-]*)/([\w.-]+)", re.I)
_ARXIV = re.compile(
    r"(?:arxiv\.org/(?:abs|pdf|html)/|huggingface\.co/papers/|arxiv:\s?)(\d{4}\.\d{4,5})", re.I
)
_HF = re.compile(r"huggingface\.co/([A-Za-z0-9][\w.-]*)/([\w.-]+)", re.I)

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


def keys_for(item: Item) -> set[str]:
    keys: set[str] = set()
    if item.source == "github":
        keys.add(f"gh:{item.external_id.lower()}")
    elif item.source == "arxiv":
        keys.add(f"arxiv:{item.external_id.split('v')[0]}")
    elif item.kind == "hf_paper":
        keys.add(f"arxiv:{item.external_id.removeprefix('paper:')}")
    elif item.kind == "hf_model":
        keys.add(f"hf:{item.external_id.removeprefix('model:').lower()}")

    text = f"{item.url or ''} {(item.body or '')[:3000]}"
    for owner, repo in _GH.findall(text):
        if owner.lower() not in _GH_RESERVED and repo:
            keys.add(f"gh:{owner.lower()}/{_clean_repo(repo)}")
    for arxiv_id in _ARXIV.findall(text):
        keys.add(f"arxiv:{arxiv_id}")
    for owner, name in _HF.findall(text):
        if owner.lower() not in _HF_RESERVED:
            keys.add(f"hf:{owner.lower()}/{_clean_repo(name)}")
    return keys
