from jobs.links import keys_for
from jobs.tests.conftest import mk


def test_github_item_key_and_body_links():
    it = mk("github", "Acme/FastThing", "Acme/FastThing", body="See https://arxiv.org/abs/2512.01234v2")
    assert keys_for(it) == {"gh:acme/fastthing", "arxiv:2512.01234", "name:fastthing@acme"}


def test_hn_link_to_repo_and_hf_model():
    it = mk("hn", "1", "Show HN: FastThing",
            body="https://github.com/acme/fastthing.git\nweights at https://huggingface.co/acme/Fast-7B")
    assert keys_for(it) == {"gh:acme/fastthing", "hf:acme/fast-7b"}


def test_reserved_paths_are_ignored():
    it = mk("hn", "2", "x", body="https://github.com/orgs/foo https://huggingface.co/datasets/foo/bar "
                                "https://huggingface.co/papers/2512.00001")
    assert keys_for(it) == {"arxiv:2512.00001"}


def test_hf_kinds():
    assert keys_for(mk("hf", "model:Org/Model-X", "Org/Model-X")) == {"hf:org/model-x", "name:model-x"}
    assert keys_for(mk("hf", "paper:2512.04321", "Paper")) == {"arxiv:2512.04321"}


def test_name_keys_link_repo_model_and_paper():
    repo = mk("github", "PramaLLC/BEN3", "PramaLLC/BEN3")
    model = mk("hf", "model:PramaLLC/BEN3", "PramaLLC/BEN3")
    assert "name:ben3" in keys_for(repo) & keys_for(model)
    assert "name:x" not in keys_for(mk("github", "a/x", "a/x"))
    assert not any(k.startswith("name:") for k in keys_for(mk("github", "a/abcd", "a/abcd")))
    repo2 = mk("github", "MiniMax-AI/MiniMax-M4", "MiniMax-AI/MiniMax-M4")
    paper = mk("arxiv", "2612.1", "MiniMax-M4: Scaling Model Intelligence Under Compute Constraints")
    assert "name:minimax-m4" in keys_for(repo2) & keys_for(paper)
    assert keys_for(model) >= {"hf:pramallc/ben3"}


def test_quantized_uploads_share_base_name():
    base = mk("hf", "model:Qwen/Qwen4-35B-A3B", "Qwen/Qwen4-35B-A3B")
    quant = mk("hf", "model:unsloth/Qwen4-35B-A3B-GGUF", "unsloth/Qwen4-35B-A3B-GGUF")
    assert "name:qwen4-35b-a3b" in keys_for(base) & keys_for(quant)


def test_multiword_paper_heads_and_generic_names_are_not_keys():
    paper = mk("arxiv", "2612.2", "Seoul Drive Model: Turning Streets into Worlds")
    assert not any(k.startswith("name:") for k in keys_for(paper))
    assert not any(k.startswith("name:") for k in keys_for(mk("github", "a/dotfiles", "a/dotfiles")))


def test_plain_names_need_matching_owner():
    hf_model = mk("hf", "model:facebook/loopmap", "facebook/loopmap")
    repo = mk("github", "facebookresearch/loopmap", "facebookresearch/loopmap")
    assert keys_for(hf_model) & keys_for(repo) == {"name:loopmap@face"}
    other = mk("hf", "model:Cactus-Compute/mirage", "Cactus-Compute/mirage")
    paper = mk("arxiv", "2612.3", "MIRAGE: Unlocking Proactive Video Understanding")
    assert not (keys_for(other) & keys_for(paper))


def test_subdomains_are_not_repos_or_models():
    """docs.github.com/en/copilot is a docs page, not the repo en/copilot (merged unrelated changelog posts)."""
    it = mk("hn", "3", "x", body="https://docs.github.com/en/copilot/concepts https://gist.github.com/a/b "
                                "https://discuss.huggingface.co/t/x https://github.com/acme/real https://www.github.com/acme/two")
    assert {k for k in keys_for(it) if k.startswith(("gh:", "hf:"))} == {"gh:acme/real", "gh:acme/two"}
