"""Bug-regression properties: citations and the cleaning step that drops unsourced output.

Each test fails on the code just before the named fix and passes now.
"""
import re

from hypothesis import example, given
from hypothesis import strategies as st

from jobs import explain, schemas
from jobs.tests.conftest import mk

WORD = st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=2, max_size=9)
SENTENCE = st.lists(WORD, min_size=2, max_size=8).map(" ".join)
CITE_NUM = st.integers(min_value=1, max_value=40)
MARKER = st.lists(CITE_NUM, min_size=1, max_size=3).map(lambda ns: "[" + ", ".join(map(str, ns)) + "]")
_LEFTOVER = re.compile(r"\[\d{1,2}(?:\s*,\s*\d{1,2})*\]")


@given(SENTENCE, MARKER)
@example("Theta reaches 66% in fewer steps than Adam", "[1, 2]")
def test_copied_citation_numbers_are_stripped(sentence, marker):
    """ff1347d: the model's own "[1, 2]" numbering leaked into summary text next to the UI's chips."""
    out = schemas.parse_explainer({"summary": [{"text": f"{sentence} {marker}.", "source_ids": [1]}]})
    assert out.summary, "a cited sentence must survive"
    assert not _LEFTOVER.search(out.summary[0].text)
    assert out.summary[0].text == f"{sentence}."


IDENT = st.from_regex(r"[a-z][a-z_]{0,8}", fullmatch=True)


@given(SENTENCE, IDENT, st.integers(0, 99), st.integers(1000, 2999))
@example("read the first item", "arr", 0, 2024)
def test_array_indexes_and_years_survive_stripping(sentence, ident, index, year):
    """ac38a98: stripping citation numbers also ate code like arr[0] and bracketed years like [2024]."""
    text = f"{sentence} {ident}[{index}] as of [{year}]"
    assert schemas.strip_inline_cites(text) == text


@given(st.lists(MARKER, min_size=1, max_size=3).map(" ".join), SENTENCE)
@example("[1]", "a real sentence")
def test_elements_left_empty_by_stripping_are_dropped(markers, real):
    """ac38a98: a sentence or row that was only citation numbers became an empty, still-shown element."""
    out = schemas.parse_explainer({
        "summary": [{"text": markers, "source_ids": [1]}, {"text": real, "source_ids": [1]}],
        "legit_rows": [{"claim": markers, "finding": real, "status": "ok", "source_ids": [1]}],
    })
    assert all(s.text.strip() for s in out.summary)
    assert [s.text for s in out.summary] == [real]
    assert all(r.claim.strip() and r.finding.strip() for r in out.legit_rows)


ID_SETS = st.sets(st.integers(1, 30), max_size=4)


@given(SENTENCE, ID_SETS, ID_SETS, SENTENCE, ID_SETS, st.sets(st.integers(1, 30), min_size=1, max_size=6))
@example("Python devs", set(), set(), "LLM token", set(), {1, 2})
def test_uncited_one_line_fields_are_dropped(affects, affects_ids, reason_ids, term_def, term_ids, valid):
    """bfd80db: affects, the Skip reason and glossary terms were shown with no source behind them."""
    out = schemas.parse_explainer({
        "affects": affects, "affects_source_ids": sorted(affects_ids),
        "action": "skip", "action_reason": affects, "action_source_ids": sorted(reason_ids),
        "glossary": [{"term": "token", "definition": term_def, "source_ids": sorted(term_ids)}],
    })
    out = schemas.clean_explainer(out, valid, set(), set(), set())
    cited = lambda ids: bool(ids) and ids <= valid
    assert (out.affects is not None) == cited(affects_ids)
    assert (out.action_reason is not None) == cited(reason_ids)
    assert (len(out.glossary) == 1) == cited(term_ids)
    for g in out.glossary:
        assert g.source_ids and set(g.source_ids) <= valid


@given(SENTENCE, ID_SETS, st.sets(st.integers(2, 30), min_size=1, max_size=6))
@example("Quantum computers crack ECC", set(), {2, 3})
def test_uncited_claim_summary_is_dropped(summary, ids, valid):
    """bfd80db: a breakout's claim summary was shown with no source behind it (10 of 10 in the hand-check)."""
    out = schemas.parse_claimcheck({"claim_summary": summary, "claim_summary_source_ids": sorted(ids)})
    out = schemas.clean_claimcheck(out, valid | {1}, 1)
    assert (out.claim_summary is not None) == (bool(ids) and ids <= valid | {1})


HOST = st.from_regex(r"[a-z]{3,10}\.(com|org|io)", fullmatch=True)
PATH = st.lists(st.from_regex(r"[a-z0-9]{1,8}", fullmatch=True), min_size=1, max_size=3).map("/".join)


@st.composite
def url_variant(draw):
    host, path = draw(HOST), draw(PATH)
    stored = f"https://{host}/{path}"
    scheme = draw(st.sampled_from(["https://", "http://"]))
    www = draw(st.sampled_from(["", "www."]))
    slash = draw(st.sampled_from(["", "/"]))
    frag = draw(st.sampled_from(["", "#readme", "#install"]))
    variant = f"{scheme}{www}{host}/{path}{slash}{frag}"
    if draw(st.booleans()):
        variant = variant.upper() if not frag else variant
    return stored, variant


@given(url_variant(), st.sampled_from(["try", "read"]))
@example(("https://github.com/acme/fastthing", "https://github.com/acme/fastthing/"), "try")
def test_action_link_survives_small_url_differences(urls, action):
    """19f3897 (review loop PR 1): an action URL differing only by scheme, www, case, slash or
    fragment from the stored source was treated as unsourced, and the Try/Read card vanished."""
    stored, variant = urls
    out = schemas.parse_explainer({"action": action, "action_url": variant})
    out = schemas.clean_explainer(out, {1}, set(), {stored}, set())
    assert out.action == action
    assert out.action_url == stored


@given(st.sampled_from(["try", "read"]), st.integers(1, 90),
       st.sampled_from(["min read", "minute read", "min setup", "minutes to set up", "min install"]))
@example("try", 12, "min read")
def test_action_meta_matches_action_type(action, minutes, unit):
    """19f3897 (review loop PR 1): setup time and reading time got swapped ("12 min read" on a Try it card)."""
    url = "https://github.com/acme/fastthing"
    out = schemas.parse_explainer({"action": action, "action_url": url, "action_meta": f"~{minutes} {unit}"})
    out = schemas.clean_explainer(out, {1}, set(), {url}, set())
    if out.action_meta:
        assert ("read" in out.action_meta.lower()) == (out.action == "read")


DISCUSSION = st.builds(
    lambda src, n, score, comments, hrs: mk(src, f"{src}{n}", f"Claim number {n} beats GPT",
                                            score=score, comments=comments, hours_ago=hrs),
    st.sampled_from(["hn", "reddit"]), st.integers(0, 10_000), st.integers(0, 5000), st.integers(0, 500),
    st.integers(1, 100))


@given(st.lists(DISCUSSION, min_size=1, max_size=6, unique_by=lambda it: it.key),
       st.sampled_from(["verified", "mixed", "mostly_hype"]))
def test_verdict_needs_paper_repo_or_docs_evidence(items, verdict):
    """2f12c8b: a verdict could stand on an HN thread alone, because the earliest discussion
    was filed as the "origin" and origin rows counted as primary evidence."""
    sources = explain.build_sources(items)
    for i, s in enumerate(sources, 1):
        s.id = 100 + i
    rows = [{"claim": "beats GPT", "finding": "it says so", "status": "ok", "source_ids": [i]}
            for i in range(1, len(sources) + 1)]
    out = schemas.parse_explainer({"summary": [{"text": "x", "source_ids": [1]}], "legit_verdict": verdict,
                                   "legit_confidence": "high", "legit_rows": rows})
    out = explain.finalize(out, sources)
    assert out.legit_verdict == "too_early"
