from jobs.schemas import ClaimCheckOut, ExplainerOut, strip_inline_cites


def test_strip_inline_cites_removes_bracketed_numbers_only():
    assert strip_inline_cites("Faster than Adam [1, 2].") == "Faster than Adam."
    assert strip_inline_cites("Works on GPUs [3][4] and CPUs [1–2].") == "Works on GPUs and CPUs."
    assert strip_inline_cites("Uses x[i] arrays and [beta] flags") == "Uses x[i] arrays and [beta] flags"
    assert strip_inline_cites("Uses arr[0] and Tensor[3, 4] in [2024]") == "Uses arr[0] and Tensor[3, 4] in [2024]"


def test_rows_left_empty_are_dropped():
    from jobs.schemas import Row
    import pytest
    with pytest.raises(ValueError):
        Row.model_validate({"claim": "[1]", "finding": "x", "source_ids": [1]})


def test_explainer_and_claimcheck_text_fields_are_cleaned():
    ex = ExplainerOut.model_validate({
        "summary": [{"text": "A model [1].", "source_ids": [1]}],
        "affects": "ML engineers [2]", "action_reason": "Narrow audience [1, 3].",
        "legit_rows": [{"claim": "Fast [1]", "finding": "Paper shows 2x [2].", "source_ids": [2]}],
        "glossary": [{"term": "VAE", "definition": "An autoencoder [1].", "source_ids": [1]}],
    })
    assert ex.summary[0].text == "A model."
    assert (ex.affects, ex.action_reason) == ("ML engineers", "Narrow audience.")
    assert (ex.legit_rows[0].claim, ex.legit_rows[0].finding) == ("Fast", "Paper shows 2x.")
    assert ex.glossary[0].definition == "An autoencoder."
    cc = ClaimCheckOut.model_validate({"claim_summary": "It beats GPT [1].", "context": {"text": "Context [2]."}})
    assert (cc.claim_summary, cc.context.text) == ("It beats GPT.", "Context.")
