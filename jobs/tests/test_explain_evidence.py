"""A legit check must be checked against the primary source when one exists.

Dec 13 audit: 4 of 5 "too early" explainers (GPT-6.3 Astra, Theta, Universal Brain, iDroid) had the
company post, model card or repo in their sources, but every legit row cited only HN comments, so
the verdict was forced to "too early" on a confirmed tier-1 launch."""
import json
from datetime import datetime, timezone

from jobs import explain
from jobs.budget import Budget
from jobs.explain import SourceRow, numbered
from jobs.xai import XAIResult

SOURCES = [
    SourceRow("origin", "GPT-6.3 Astra", "Hacker News", "a", "https://news.ycombinator.com/item?id=1", None, None, id=1),
    SourceRow("primary", "Introducing GPT-6.3 Astra", "Blog", "openai", "https://openai.com/index/x", None, None,
              id=2, evidence=True),
    SourceRow("post", "big leap in usability", "Hacker News", "u", "https://news.ycombinator.com/item?id=3", None, None, id=3),
]


def reply(row_ids):
    return json.dumps({"summary": [{"text": "A model.", "source_ids": [2]}], "legit_verdict": "verified",
                       "legit_confidence": "medium",
                       "legit_rows": [{"claim": "big leap", "finding": "f", "status": "ok", "source_ids": row_ids}]})


class Scripted:
    def __init__(self, *texts):
        self.texts, self.prompts = list(texts), []

    def respond(self, prompt, **kw):
        self.prompts.append(prompt)
        return XAIResult(self.texts.pop(0), [], 0.0, {})


def test_evidence_sources_are_marked_in_the_prompt():
    blocks = numbered(SOURCES).split("\n\n")
    assert ["EVIDENCE" in b for b in blocks] == [False, True, False]


def test_rows_citing_only_comments_get_one_corrective_retry():
    llm = Scripted(reply([3]), reply([3, 2]))
    out = explain.generate(llm, Budget(0, 85), {"name": "T", "slug": "t"}, SOURCES)
    assert len(llm.prompts) == 2 and "Sources [2] are EVIDENCE" in llm.prompts[1]
    final = explain.finalize(out, SOURCES)
    assert final.legit_verdict == "verified"


def test_second_miss_keeps_the_reply_and_the_verdict_stays_too_early():
    llm = Scripted(reply([3]), reply([3]))
    out = explain.generate(llm, Budget(0, 85), {"name": "T", "slug": "t"}, SOURCES)
    assert len(llm.prompts) == 2 and out is not None
    assert explain.finalize(out, SOURCES).legit_verdict == "too_early"


def test_no_retry_when_no_source_is_evidence():
    no_evidence = [s for s in SOURCES if not s.evidence]
    llm = Scripted(reply([3]))
    explain.generate(llm, Budget(0, 85), {"name": "T", "slug": "t"}, no_evidence)
    assert len(llm.prompts) == 1


def test_good_first_reply_costs_one_call():
    llm = Scripted(reply([2]))
    explain.generate(llm, Budget(0, 85), {"name": "T", "slug": "t"}, SOURCES)
    assert len(llm.prompts) == 1


def test_a_row_with_an_unknown_id_does_not_count_as_citing_evidence():
    llm = Scripted(reply([2, 99]), reply([2]))
    out = explain.generate(llm, Budget(0, 85), {"name": "T", "slug": "t"}, SOURCES)
    assert len(llm.prompts) == 2 and explain.finalize(out, SOURCES).legit_verdict == "verified"


def test_third_party_port_is_a_source_but_not_evidence():
    """Hand-check, Dec 13: Cohere Transcribe 2.0 got "verified" from an unofficial Metal port of the model."""
    from jobs.explain import build_sources
    from jobs.tests.conftest import mk
    card = mk("hf", "CohereLabs/cohere-transcribe-2", "cohere-transcribe-2",
              url="https://huggingface.co/CohereLabs/cohere-transcribe-2")
    port = mk("github", "someone/cohere-transcribe-metal", "cohere-transcribe-metal", hours_ago=1,
              url="https://github.com/someone/cohere-transcribe-metal")
    quant = mk("hf", "someone/cohere-transcribe-2-GGUF", "cohere-transcribe-2-GGUF", hours_ago=1,
               url="https://huggingface.co/someone/cohere-transcribe-2-GGUF")
    rows = {r.url: r for r in build_sources([card, port, quant])}
    assert rows[card.url].evidence
    assert not rows[port.url].evidence and not rows[quant.url].evidence
    assert rows[port.url].kind == "primary"      # still listed, still a "Try it" candidate


def test_framework_repos_and_lab_ports_stay_evidence():
    from jobs.explain import is_derivative
    from jobs.tests.conftest import mk
    assert not is_derivative(mk("github", "ml-explore/mlx", "mlx", url="https://github.com/ml-explore/mlx"))
    assert not is_derivative(mk("github", "ml-explore/mlx-lm", "mlx-lm", url="https://github.com/ml-explore/mlx-lm"))
    assert not is_derivative(mk("github", "onnx/onnx-tensorrt", "onnx-tensorrt",
                                url="https://github.com/onnx/onnx-tensorrt"))
    assert is_derivative(mk("hf", "model:mlx-community/Qwen3-8B-6bit", "Qwen3-8B-6bit",
                            url="https://huggingface.co/mlx-community/Qwen3-8B-6bit"))
    assert not is_derivative(mk("github", "microsoft/onnxruntime", "onnxruntime",
                                url="https://github.com/microsoft/onnxruntime"))
    assert not is_derivative(mk("github", "openai/whisper-onnx", "whisper-onnx",
                                url="https://github.com/openai/whisper-onnx"))
    assert not is_derivative(mk("arxiv", "2512.1", "A GGUF study", url="https://arxiv.org/abs/2512.00001"))
