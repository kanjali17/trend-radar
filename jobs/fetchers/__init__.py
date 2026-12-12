from .arxiv import fetch_arxiv
from .github import fetch_github
from .hf import fetch_hf
from .hn import fetch_hn
from .reddit import fetch_reddit
from .rss import fetch_rss

FETCHERS = {
    "hn": fetch_hn,
    "reddit": fetch_reddit,
    "github": fetch_github,
    "hf": fetch_hf,
    "arxiv": fetch_arxiv,
    "rss": fetch_rss,
}
