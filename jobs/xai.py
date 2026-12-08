"""Minimal xAI Responses API client (https://api.x.ai/v1/responses).

Uses httpx directly. Every call returns its cost: `usage.cost_in_usd_ticks / 1e10`
when the API reports it, otherwise an estimate from token and X Search counts.
"""
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass

import httpx

log = logging.getLogger(__name__)
URL = "https://api.x.ai/v1/responses"
MODEL = os.environ.get("XAI_MODEL", "grok-4.3")
# Prices (Dec 2026, grok-4.3): $1.25 / $2.50 per 1M tokens; X Search $5 per 1k posts, $10 per 1k profiles.
PRICE_IN, PRICE_OUT = 1.25 / 1e6, 2.50 / 1e6
PRICE_POST, PRICE_PROFILE = 5 / 1000, 10 / 1000


@dataclass
class XAIResult:
    text: str
    citations: list[str]
    cost_usd: float
    raw: dict


def cost_of(usage: dict) -> float:
    ticks = usage.get("cost_in_usd_ticks")
    if ticks is not None:
        return float(ticks) / 1e10
    tool = usage.get("server_side_tool_usage_details") or {}
    return (
        (usage.get("input_tokens") or 0) * PRICE_IN
        + (usage.get("output_tokens") or 0) * PRICE_OUT
        + (tool.get("x_posts_fetched") or 0) * PRICE_POST
        + (tool.get("x_users_fetched") or 0) * PRICE_PROFILE
    )


def output_text(payload: dict) -> str:
    if payload.get("output_text"):
        return payload["output_text"]
    parts = []
    for item in payload.get("output", []):
        if item.get("type") == "message":
            for c in item.get("content", []):
                if c.get("type") in ("output_text", "text"):
                    parts.append(c.get("text", ""))
    return "".join(parts)


def citations_of(payload: dict) -> list[str]:
    urls = list(payload.get("citations") or [])
    for item in payload.get("output", []):
        for c in item.get("content", []) or []:
            for a in c.get("annotations", []) or []:
                if a.get("url"):
                    urls.append(a["url"])
    return list(dict.fromkeys(urls))


def parse_json(text: str):
    """Pull the first JSON object/array out of a model reply (tolerates ``` fences)."""
    text = re.sub(r"\[\[\d+\]\]\([^)]*\)", "", text)        # strip inline citation links
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1)
    start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=-1)
    if start < 0:
        raise ValueError("no JSON in reply")
    return json.JSONDecoder().raw_decode(text[start:])[0]


class XAI:
    def __init__(self, api_key: str | None = None, client: httpx.Client | None = None):
        self.api_key = api_key or os.environ.get("XAI_API_KEY", "")
        self.client = client or httpx.Client(timeout=httpx.Timeout(180.0))

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def respond(self, prompt: str, *, system: str | None = None, tools: list | None = None,
                max_turns: int | None = None, max_output_tokens: int = 4000) -> XAIResult:
        body: dict = {"model": MODEL, "input": [], "max_output_tokens": max_output_tokens}
        if system:
            body["input"].append({"role": "system", "content": system})
        body["input"].append({"role": "user", "content": prompt})
        if tools:
            body["tools"] = tools
        if max_turns:
            body["max_turns"] = max_turns
        resp = self.client.post(URL, json=body, headers={"Authorization": f"Bearer {self.api_key}"})
        if resp.status_code >= 400:
            raise RuntimeError(f"xAI {resp.status_code}: {resp.text[:300]}")
        payload = resp.json()
        cost = cost_of(payload.get("usage") or {})
        return XAIResult(output_text(payload), citations_of(payload), cost, payload)


def render(template: str, **values) -> str:
    """Fill {name} placeholders in one pass. Unlike str.format, literal JSON braces in the
    prompt are left alone, and braces inside the inserted values are never re-expanded."""
    return re.sub(r"\{([a-z_]+)\}", lambda m: str(values[m.group(1)]) if m.group(1) in values else m.group(0),
                  template)
