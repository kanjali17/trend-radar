"""Pydantic schemas for LLM output, and the cleaning step that drops anything unsourced.

Hard rule (spec): every generated sentence, legit-check row and take cites a stored source.
Elements whose source ids are missing or not in the provided set are dropped, not shown.
"""
from __future__ import annotations

import re
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field, ValidationError, field_validator

INTEREST_TAGS = ("python", "llm-apps", "computer-vision", "robotics", "mobile", "infra", "startups",
                 "research", "policy")


def _id_list(v):
    """The model sometimes sends null or a bare number for an id list; treat those as uncited/one id."""
    if v is None:
        return []
    if isinstance(v, int):
        return [v]
    return v


# Source ids for a one-line field or glossary term (the model's 1-based positions, then stored ids).
SourceIds = Annotated[list[int], BeforeValidator(_id_list)]


# Models sometimes copy the numbering into the prose ("... faster than Adam [1, 2]."). The UI adds its own chips.
# Only " [n]" groups after a space and before punctuation or the end, so arr[0], [2024] and "[beta]" survive.
_INLINE_CITE = re.compile(r"(?:^\s*|\s+)(?:\[\d{1,2}(?:\s*[,;–-]\s*\d{1,2})*\])+(?=[\s.,;:!?)]|$)")


def strip_inline_cites(text: str) -> str:
    return _INLINE_CITE.sub("", text).strip()


def _required_clean(v: str) -> str:
    """For required text: strip copied citation numbers, and reject what is left empty so the element is dropped."""
    v = strip_inline_cites(v)
    if not v:
        raise ValueError("empty after removing citation numbers")
    return v


class CitedText(BaseModel):
    text: str
    source_ids: list[int] = Field(default_factory=list)

    @field_validator("text")
    @classmethod
    def _no_inline_cites(cls, v: str) -> str:
        return _required_clean(v)


class Row(BaseModel):
    claim: str
    finding: str
    status: Literal["ok", "warn", "false"] = "warn"
    source_ids: list[int] = Field(default_factory=list)

    @field_validator("claim", "finding")
    @classmethod
    def _no_inline_cites(cls, v: str) -> str:
        return _required_clean(v)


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

    @field_validator("event")
    @classmethod
    def _no_inline_cites(cls, v: str) -> str:
        return _required_clean(v)

    @field_validator("date")
    @classmethod
    def iso_date(cls, v: str) -> str:
        if not re.match(r"^\d{4}-\d{2}-\d{2}", v):
            raise ValueError("date must be YYYY-MM-DD")
        return v[:10]


class Term(BaseModel):
    term: str
    definition: str
    source_ids: SourceIds = Field(default_factory=list)

    @field_validator("definition")
    @classmethod
    def _no_inline_cites(cls, v: str) -> str:
        return _required_clean(v)


class ExplainerOut(BaseModel):
    summary: list[CitedText] = Field(default_factory=list)
    eli5: list[CitedText] = Field(default_factory=list)
    affects: str | None = None
    affects_source_ids: SourceIds = Field(default_factory=list)
    action: Literal["try", "read", "skip"] | None = None
    action_label: str | None = None
    action_url: str | None = None
    action_meta: str | None = None
    action_reason: str | None = None
    action_source_ids: SourceIds = Field(default_factory=list)   # back action_reason
    legit_verdict: Literal["verified", "mixed", "mostly_hype", "too_early"] = "too_early"
    legit_confidence: Literal["low", "medium", "high"] = "low"
    legit_rows: list[Row] = Field(default_factory=list)
    takes: list[TakeOut] = Field(default_factory=list)
    timeline: list[Event] = Field(default_factory=list)
    glossary: list[Term] = Field(default_factory=list)
    interest_tags: list[str] = Field(default_factory=list)

    @field_validator("affects", "action_reason")
    @classmethod
    def _no_inline_cites(cls, v: str | None) -> str | None:
        return (strip_inline_cites(v) or None) if v else v


class ClaimCheckOut(BaseModel):
    claim_summary: str | None = None
    claim_summary_source_ids: SourceIds = Field(default_factory=list)
    claim_rows: list[Row] = Field(default_factory=list)
    verdict: Literal["checks_out", "overstated", "unverified", "false"] = "unverified"
    context: CitedText | None = None

    @field_validator("claim_summary")
    @classmethod
    def _no_inline_cites(cls, v: str | None) -> str | None:
        return (strip_inline_cites(v) or None) if v else v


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


def remap_ids(ids: list[int], pos_to_id: dict[int, int]) -> list[int]:
    """Map the model's 1-based source positions to stored source ids. One unknown position
    makes the whole list uncited ([]), so the element it backs gets dropped."""
    return [pos_to_id[i] for i in ids] if all(i in pos_to_id for i in ids) else []


def _cited(text: str | None, ids: list[int], valid: set[int]) -> tuple[str | None, list[int]]:
    """A generated one-liner and its ids, or (None, []) when it is blank or not fully cited."""
    if text and text.strip() and _ok(ids, valid):
        return text, ids
    return None, []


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
    out.glossary = [g for g in out.glossary if g.term.strip() and g.definition.strip() and _ok(g.source_ids, valid)]
    out.affects, out.affects_source_ids = _cited(out.affects, out.affects_source_ids, valid)
    out.action_reason, out.action_source_ids = _cited(out.action_reason, out.action_source_ids, valid)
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
    out.claim_summary, out.claim_summary_source_ids = _cited(out.claim_summary, out.claim_summary_source_ids, valid)
    if not out.claim_rows:
        out.verdict = "unverified"
    return out
