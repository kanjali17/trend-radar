import json
from datetime import datetime, timezone

from jobs import run_signal, sentiment
from jobs.voices import Author, Post, VoiceVerdict
from jobs.xai import XAIResult

A = Author(source="x", handle="a")


def post(text, i="1"):
    return Post("x", i, f"https://x.com/a/status/{i}", text, A)


class Fake:
    enabled = True

    def __init__(self, reply):
        self.reply = reply

    def respond(self, prompt, **kw):
        return XAIResult(json.dumps(self.reply), [], 0.0, {})


def test_labels_need_a_real_quote_from_the_post():
    posts = [post("Ran it on our evals and it is genuinely faster than last month's release.", "1"),
             post("The benchmark numbers look cherry-picked to me, no ablations at all.", "2"),
             post("Released today with weights on Hugging Face.", "3")]
    llm = Fake({"labels": [
        {"n": 1, "stance": "positive", "quote": "genuinely faster than last month's release"},
        {"n": 2, "stance": "skeptical", "quote": "they clearly faked everything"},      # not in the post
        {"n": 3, "stance": "neutral", "quote": ""},
        {"n": 9, "stance": "positive", "quote": "out of range"},
        {"n": 1, "stance": "ecstatic", "quote": "genuinely faster"}]})                 # bad stance ignored
    out = sentiment.label(llm, "Model", None, posts)
    assert out == [("positive", "genuinely faster than last month's release"), (None, None), ("neutral", None)]


def test_bad_json_drops_all_labels_but_does_not_raise():
    class Broken(Fake):
        def respond(self, prompt, **kw):
            return XAIResult("not json", [], 0.0, {})
    assert sentiment.label(Broken(None), "T", None, [post("x y z")]) == [(None, None)]


def test_lexicon_fallback_without_llm():
    class Off:
        enabled = False
    out = sentiment.label(Off(), "T", None, [post("Impressive, and it works well"), post("Overhyped and buggy"),
                                              post("Impressive but buggy"), post("Shipped today")])
    assert [s for s, _ in out] == ["positive", "skeptical", "mixed", "neutral"]


def test_mood_is_credibility_weighted_and_ignores_unlabelled():
    m = sentiment.mood([(1.0, "positive"), (0.5, "skeptical"), (0.5, "skeptical"), (0.9, None)])
    assert m["positive"] == 0.5 and m["skeptical"] == 0.5 and m["neutral"] == 0.0
    assert sentiment.mood([]) == {"positive": 0.0, "mixed": 0.0, "skeptical": 0.0, "neutral": 0.0}
    assert sentiment.score({"positive": 0.6, "mixed": 0.2, "skeptical": 0.2, "neutral": 0}) == 40
    assert sentiment.score({"positive": 0, "mixed": 0, "skeptical": 0, "neutral": 1}) == 0


def test_best_pair_picks_most_credible_each_side():
    v = lambda c: VoiceVerdict(True, credibility=c)
    kept = [(post("a", "1"), v(0.6), "positive"), (post("b", "2"), v(0.9), "positive"),
            (post("c", "3"), v(0.7), "skeptical"), (post("d", "4"), v(1.0), "neutral")]
    pos, neg = sentiment.best_pair(kept)
    assert pos[0].external_id == "2" and neg[0].external_id == "3"


def test_topic_terms():
    assert run_signal.topic_terms("GPT-6.3 Astra launch") == ["GPT-6.3 Astra launch", "GPT-6.3"]
    assert run_signal.topic_terms("o3") == ["o3"]
    assert run_signal.topic_terms("DeepSeek V4 open weights") == ["DeepSeek V4 open weights", "DeepSeek"]
    # Generic words from the first live X run: each pulled in unrelated, paid-for authors.
    assert run_signal.topic_terms("Universal Brain Model") == ["Universal Brain Model"]
    assert run_signal.topic_terms("Cohere Transcribe 2.0") == ["Cohere Transcribe 2.0"]
    assert run_signal.topic_terms("OpenFace") == ["OpenFace"]
    # Review of PR 23: broad platforms, possessives and quotes.
    assert run_signal.topic_terms("OpenAI o3 pro") == ["OpenAI o3 pro"]
    assert run_signal.topic_terms("DeepSeek’s V4") == ["DeepSeek’s V4", "DeepSeek"]
    assert run_signal.topic_terms('"Vibe coding" backlash') == ["Vibe coding backlash"]
