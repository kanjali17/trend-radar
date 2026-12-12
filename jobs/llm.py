"""Free-tier LLM client for explainers and claim checks.

Any OpenAI-compatible chat-completions endpoint works. The default is Google's Gemini API
free tier (key from https://aistudio.google.com/apikey) through its OpenAI-compatible endpoint.
Override with LLM_BASE_URL / LLM_MODEL / LLM_API_KEY to use another free provider.

Exposes the same `respond()` / `enabled` interface as `xai.XAI`, so explain.py and
claimcheck.py don't care which one they get. Cost is reported as 0 (free tier).
"""
from __future__ import annotations

import logging
import os
import time

import httpx

from .xai import XAI, XAIResult

log = logging.getLogger(__name__)
GEMINI_OPENAI = "https://generativelanguage.googleapis.com/v1beta/openai"
DEFAULT_MODEL = "gemini-3.8-flash"
# Separate free quota; used when the main model is rate-limited.
FALLBACK_MODEL = "gemini-3.1-flash-lite"


class ChatLLM:
    def __init__(self, api_key: str | None = None, base_url: str | None = None, model: str | None = None,
                 client: httpx.Client | None = None, min_interval: float | None = None):
        self.api_key = api_key or os.environ.get("LLM_API_KEY") or os.environ.get("GEMINI_API_KEY", "")
        self.base_url = (base_url or os.environ.get("LLM_BASE_URL") or GEMINI_OPENAI).rstrip("/")
        self.model = model or os.environ.get("LLM_MODEL") or DEFAULT_MODEL
        fb = os.environ.get("LLM_FALLBACK_MODEL", FALLBACK_MODEL if not base_url and not os.environ.get("LLM_BASE_URL") else "")
        self.fallback = fb if fb and fb != self.model else None
        self.client = client or httpx.Client(timeout=httpx.Timeout(120.0))
        # Free tiers are rate-limited per minute; space calls out a little.
        self.min_interval = float(os.environ.get("LLM_MIN_INTERVAL", "4")) if min_interval is None else min_interval
        self._last = 0.0

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def respond(self, prompt: str, *, system: str | None = None, tools: list | None = None,
                max_turns: int | None = None, max_output_tokens: int = 4000) -> XAIResult:
        if tools:
            raise ValueError("ChatLLM has no server-side tools")
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        models = [self.model] + ([self.fallback] if self.fallback else [])
        for model in models:
            body = {"model": model, "messages": messages, "max_tokens": max_output_tokens,
                    "response_format": {"type": "json_object"}}
            for attempt in range(3):
                wait = self.min_interval - (time.monotonic() - self._last)
                if wait > 0:
                    time.sleep(wait)
                self._last = time.monotonic()
                resp = self.client.post(f"{self.base_url}/chat/completions", json=body,
                                        headers={"Authorization": f"Bearer {self.api_key}"})
                if resp.status_code == 429 and "PerDay" in resp.text:
                    # A daily quota won't come back in a minute: go straight to the fallback model.
                    log.warning("LLM daily quota used up on %s", model)
                    break
                if resp.status_code == 429 or resp.status_code >= 500:
                    delay = 15 * (attempt + 1)
                    # The body says whether a 429 is a per-minute limit, a daily quota or overload.
                    log.warning("LLM %s on %s; retrying in %ss: %s", resp.status_code, model, delay,
                                " ".join(resp.text[:240].split()))
                    time.sleep(delay)
                    continue
                if resp.status_code >= 400:
                    raise RuntimeError(f"LLM {resp.status_code}: {resp.text[:300]}")
                payload = resp.json()
                text = (payload.get("choices") or [{}])[0].get("message", {}).get("content") or ""
                if model != self.model:
                    log.info("used fallback model %s", model)
                    self.model = model        # stick with the model that has quota for the rest of the run
                return XAIResult(text, [], 0.0, payload)
            log.warning("%s still rate-limited; %s", model, "trying fallback" if model != models[-1] else "giving up")
        raise RuntimeError("LLM rate-limited after retries")

def pick_llm():
    """Free LLM first (the default); xAI only if it is the only key configured."""
    free = ChatLLM()
    if free.enabled:
        return free
    xai = XAI()
    return xai if xai.enabled else free
