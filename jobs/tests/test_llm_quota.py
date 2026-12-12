"""ChatLLM goes straight to its fallback model when the daily quota is gone (no network)."""
import httpx

from jobs import llm as llm_mod
from jobs.llm import ChatLLM

DAILY = '{"error": {"code": 429, "details": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}}'
OK = '{"choices": [{"message": {"content": "{\\"ok\\": true}"}}]}'


def test_daily_quota_skips_retries_and_uses_fallback(monkeypatch):
    calls = []

    def handler(request):
        model = __import__("json").loads(request.content)["model"]
        calls.append(model)
        return httpx.Response(429, text=DAILY) if model == "main" else httpx.Response(200, text=OK)

    slept = []
    monkeypatch.setattr(llm_mod.time, "sleep", lambda s: slept.append(s))
    client = ChatLLM(api_key="k", model="main", client=httpx.Client(transport=httpx.MockTransport(handler)),
                     min_interval=0)
    client.fallback = "lite"
    out = client.respond("hi")
    assert out.text == '{"ok": true}'
    assert calls == ["main", "lite"]                  # one try on the exhausted model, no 15/30/45s waits
    assert not [s for s in slept if s >= 15]
    assert client.model == "lite"
