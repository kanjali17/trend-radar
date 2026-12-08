from jobs.naming import categorize, clean_title, name_topic, slugify
from jobs.tests.conftest import mk


def test_clean_title():
    assert clean_title("Show HN: FastThing – a tiny vector DB") == "FastThing – a tiny vector DB"
    assert clean_title("[R] Sparse attention at scale") == "Sparse attention at scale"


def test_name_prefers_repo_then_paper():
    repo = mk("github", "acme/fastthing", "acme/fastthing", body="A tiny vector DB in Rust.\nTopics: rust")
    hn = mk("hn", "1", "Show HN: FastThing, a vector DB")
    assert name_topic([hn, repo], {}) == ("fastthing", "A tiny vector DB in Rust.")
    paper = mk("arxiv", "2512.1", "SparseFormer: Efficient attention for long context")
    assert name_topic([hn, paper], {}) == ("SparseFormer", "Efficient attention for long context")


def test_categories():
    assert categorize([mk("hf", "model:a/b", "a/b")], "b", None) == "Models"
    assert categorize([mk("github", "a/b", "a/b")], "b", None) == "Tools"
    assert categorize([mk("arxiv", "1", "x")], "x", None) == "Research"
    assert categorize([mk("hn", "1", "Acme raises $2B Series C")], "Acme", None) == "Companies"
    assert categorize([mk("hn", "1", "Authors sue Acme over training data")], "x", None) == "Drama"


def test_slugify_unique():
    taken = {"fastthing"}
    assert slugify("FastThing", taken) == "fastthing-2"
    assert slugify("FastThing", taken) == "fastthing-3"


def test_guess_interests():
    from jobs.models import Item
    from jobs.naming import guess_interests

    items = [Item(source="arxiv", external_id="1", url="u", title="Sparse attention KV-cache offload to SSD"),
             Item(source="github", external_id="a/b", url="u2", title="a/b", body="A Python library for agents")]
    assert guess_interests(items, "Research") == ["infra", "llm-apps", "python", "research"]
    assert guess_interests([Item(source="hn", external_id="2", url="u", title="Show HN: my bakery")], "Tools") == []
