"""Parsers against saved (trimmed) real API responses in fixtures/."""
import json
from pathlib import Path

from jobs.fetchers import arxiv, github, hf, hn, reddit
from jobs.links import keys_for
from jobs.replay import load_raw

FIX = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIX / name).read_text())


def test_hn():
    items = hn.parse(load("hn_page0.json"))
    assert items and all(i.source == "hn" for i in items)
    it = items[0]
    assert it.url.startswith("https://news.ycombinator.com/item?id=")
    assert it.score is not None and it.comments is not None and it.posted_at is not None


def test_hn_tech_filter():
    assert hn.is_tech("Show HN: my Rust CLI", "")
    assert hn.is_tech("Something", "https://github.com/a/b")
    assert not hn.is_tech("A history of medieval bread", "https://example.com")
    assert hn.is_tech("Anthropic and Apple sign a cloud deal", "") and hn.is_tech("Meta cuts 5% of staff", "")
    for title in ("Arm wrestling champion retires", "Meta-analysis of coffee and sleep",
                  "Replacing the windows in my 1920s house", "Cloud seeding in Utah"):
        assert not hn.is_tech(title, ""), title


def test_reddit_skips_stickies_and_keeps_outbound_link():
    items = reddit.parse(load("reddit_LocalLLaMA.json"))
    assert [i.external_id for i in items] == ["t3_1abcde", "t3_1fghij"]
    assert "gh:someone/kvoff" in keys_for(items[1])
    assert items[0].url.startswith("https://www.reddit.com/r/LocalLLaMA/")


def test_github():
    items = github.parse(load("github_page1.json"))
    assert len(items) == 6
    assert all(i.stars and i.url.startswith("https://github.com/") for i in items)
    assert keys_for(items[0]) >= {f"gh:{items[0].external_id.lower()}"}


def test_hf_models_and_papers():
    models = hf.parse_models(load("hf_models.json"))
    assert models[0].external_id == "model:Qwen/Qwen4-35B-A3B"
    assert models[0].likes and models[0].score
    papers = hf.parse_papers(load("hf_papers_2026-12-08.json"))
    vidu = next(p for p in papers if p.external_id == "paper:2612.05429")
    assert vidu.likes == 151
    assert vidu.posted_at.isoformat().startswith("2026-12-08")     # daily-list date
    assert {"arxiv:2612.05429", "gh:shengshu-ai/vidu-s3"} <= keys_for(vidu)


def test_arxiv():
    items = arxiv.parse((FIX / "arxiv.xml").read_bytes())
    assert len(items) == 4
    assert all(i.url.startswith("https://arxiv.org/abs/") and "v" not in i.external_id for i in items)
    assert items[0].title and items[0].body and items[0].posted_at


def test_replay_reads_every_fixture():
    kinds = {i.kind for i in load_raw(FIX)}
    assert kinds == {"hn", "reddit", "github", "hf_model", "hf_paper", "arxiv", "rss"}
