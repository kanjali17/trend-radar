from jobs.links import keys_for
from jobs.tests.conftest import mk


def test_github_item_key_and_body_links():
    it = mk("github", "Acme/FastThing", "Acme/FastThing", body="See https://arxiv.org/abs/2512.01234v2")
    assert keys_for(it) == {"gh:acme/fastthing", "arxiv:2512.01234"}


def test_hn_link_to_repo_and_hf_model():
    it = mk("hn", "1", "Show HN: FastThing",
            body="https://github.com/acme/fastthing.git\nweights at https://huggingface.co/acme/Fast-7B")
    assert keys_for(it) == {"gh:acme/fastthing", "hf:acme/fast-7b"}


def test_reserved_paths_are_ignored():
    it = mk("hn", "2", "x", body="https://github.com/orgs/foo https://huggingface.co/datasets/foo/bar "
                                "https://huggingface.co/papers/2512.00001")
    assert keys_for(it) == {"arxiv:2512.00001"}


def test_hf_kinds():
    assert keys_for(mk("hf", "model:Org/Model-X", "Org/Model-X")) == {"hf:org/model-x"}
    assert keys_for(mk("hf", "paper:2512.04321", "Paper")) == {"arxiv:2512.04321"}
