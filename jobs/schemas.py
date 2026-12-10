"""Pydantic schemas for LLM output, and the cleaning step that drops anything unsourced.

Hard rule (spec): every generated sentence, legit-check row and take cites a stored source.
Elements whose source ids are missing or not in the provided set are dropped, not shown.
"""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, field_validator

INTEREST_TAGS = ("python", "llm-apps", "computer-vision", "robotics", "mobile", "infra", "startups",
                 "research", "policy")


class CitedText(BaseModel):
    text: str
    source_ids: list[int] = Field(default_factory=list)


class Row(BaseModel):
    claim: str
    finding: str
    status: Literal["ok", "warn", "false"] = "warn"
    source_ids: list[int] = Field(default_factory=list)


class TakeOut(BaseModel):
    side: Literal["bull", "bear"]
    text: str
    author: str
    role: str | None = None
    source_id: int


class Event(BaseModel):
    date: str
    event: str
    source_id: int

    @field_validator("date")
    @classmethod
    def iso_date(cls, v: str) -> str:
        if not re.match(r"^\d{4}-\d{2}-\d{2}", v):
            raise ValueError("date must be YYYY-MM-DD")
        return v[:10]


class Term(BaseModel):
    term: str
    definition: str


class ExplainerOut(BaseModel):
    summary: list[CitedText] = Field(default_factory=list)
    eli5: list[CitedText] = Field(default_factory=list)
    affects: str | None = None
    action: Literal["try", "read", "skip"] | None = None
    action_label: str | None = None
    action_url: str | None = None
    action_meta: str | None = None
    action_reason: str | None = None
    legit_verdict: Literal["verified", "mixed", "mostly_hype", "too_early"] = "too_early"
    legit_confidence: Literal["low", "medium", "high"] = "low"
    legit_rows: list[Row] = Field(default_factory=list)
    takes: list[TakeOut] = Field(default_factory=list)
    timeline: list[Event] = Field(default_factory=list)
    glossary: list[Term] = Field(default_factory=list)
    interest_tags: list[str] = Field(default_factory=list)


class ClaimCheckOut(BaseModel):
    claim_summary: str | None = None
    claim_rows: list[Row] = Field(default_factory=list)
    verdict: Literal["checks_out", "overstated", "unverified", "false"] = "unverified"
    context: CitedText | None = None


def _lenient(model, data: dict, list_fields: list[str]):
    """Validate, dropping individual invalid list elements instead of failing the whole object."""
    data = dict(data)
    for f in list_fields:
        good = []
        sub = model.model_fields[f].annotation.__args__[0]
        for el in data.get(f) or []:
            try:
                good.append(sub.model_validate(el))
            except ValidationError:
                continue
        data[f] = good
    return model.model_validate(data)


def parse_explainer(data: dict) -> ExplainerOut:
    return _lenient(ExplainerOut, data, ["summary", "eli5", "legit_rows", "takes", "timeline", "glossary"])


def parse_claimcheck(data: dict) -> ClaimCheckOut:
    return _lenient(ClaimCheckOut, data, ["claim_rows"])


def _ok(ids: list[int], valid: set[int]) -> bool:
    return bool(ids) and all(i in valid for i in ids)


def _norm_url(url: str) -> str:
    u = url.strip().split("#")[0].rstrip("/").lower()
    for prefix in ("https://", "http://", "www."):
        u = u.removeprefix(prefix)
    return u


def match_url(url: str | None, urls: set[str], fallback: list[str] = ()) -> str | None:
    """The stored source URL the model meant, else the first primary-evidence URL, else None."""
    by_norm = {_norm_url(u): u for u in urls}
    if url and _norm_url(url) in by_norm:
        return by_norm[_norm_url(url)]
    return next((u for u in fallback if u in urls), None)


def clean_explainer(out: ExplainerOut, valid: set[int], x_post_ids: set[int], urls: set[str],
                    primary_ids: set[int], evidence_urls: list[str] = ()) -> ExplainerOut:
    out = out.model_copy(deep=True)
    out.summary = [s for s in out.summary if s.text.strip() and _ok(s.source_ids, valid)]
    out.eli5 = [s for s in out.eli5 if s.text.strip() and _ok(s.source_ids, valid)]
    out.legit_rows = [r for r in out.legit_rows if _ok(r.source_ids, valid)]
    out.takes = [t for t in out.takes if t.source_id in x_post_ids]
    out.timeline = [e for e in out.timeline if e.source_id in valid]
    out.interest_tags = [t for t in out.interest_tags if t in INTEREST_TAGS]
    # A verdict needs evidence: no surviving rows, or none citing a primary source, means "too early".
    if not out.legit_rows or not any(set(r.source_ids) & primary_ids for r in out.legit_rows):
        out.legit_verdict, out.legit_confidence = "too_early", "low"
    if out.action in ("try", "read"):
        out.action_url = match_url(out.action_url, urls, evidence_urls)
        if not out.action_url:
            out.action = None
        elif out.action_meta and ("read" in out.action_meta.lower()) != (out.action == "read"):
            out.action_meta = None
    if out.action == "skip" and not out.action_reason:
        out.action = None
    return out


def clean_claimcheck(out: ClaimCheckOut, valid: set[int], post_id: int) -> ClaimCheckOut:
    out = out.model_copy(deep=True)
    evidence = valid - {post_id}
    out.claim_rows = [r for r in out.claim_rows if _ok(r.source_ids, valid) and set(r.source_ids) & evidence]
    if out.context and not _ok(out.context.source_ids, valid):
        out.context = None
    if not out.claim_rows:
        out.verdict = "unverified"
    return out
