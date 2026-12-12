"""Bug-regression properties for breakouts and From the labs
(jobs/run_breakouts.py, jobs/fetchers/x_breakouts.py, jobs/labs.py).

Each test pins one bug we fixed; it fails on the code just before the fix and passes now.
"""
import re
from datetime import datetime, timedelta, timezone

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from jobs import run_breakouts

try:                                   # From the labs came later than the breakout fixes below
    from jobs import labs
    from jobs.voices import Author
except ImportError:                    # pragma: no cover
    labs = Author = None
from jobs.budget import Budget
from jobs.fetchers import x_breakouts

DAY = datetime(2026, 12, 12, tzinfo=timezone.utc)


def x_due(now, last_fetch):
    """x_due(now, last_fetch) today; before f14ca02 it was x_due(now) and ignored the last fetch."""
    try:
        return run_breakouts.x_due(now, last_fetch)
    except TypeError:
        return run_breakouts.x_due(now)


hours_env = st.sets(st.integers(0, 23), min_size=1, max_size=4)


# f14ca02 / PR 26 finding 1: two runs in the same listed hour both bought the X search (paid twice).
@given(hours=hours_env, first=st.integers(0, 3599), second=st.integers(0, 3599), h_index=st.integers(0, 3))
@example(hours={14}, first=300, second=3000, h_index=0)
def test_x_breakouts_are_bought_once_per_slot(hours, first, second, h_index):
    h = sorted(hours)[h_index % len(hours)]
    a, b = sorted((first, second))
    t1 = DAY.replace(hour=h) + timedelta(seconds=a)
    t2 = DAY.replace(hour=h) + timedelta(seconds=b)
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("X_BREAKOUTS", "daily")
        mp.setenv("X_BREAKOUT_HOURS", ",".join(map(str, hours)))
        assert x_due(t1, t1 - timedelta(days=1))
        assert not x_due(t2, t1)                      # already fetched in this slot


# f14ca02 / PR 26 finding 1: a run that started late (past the listed hour) skipped the day's X search.
@given(hours=hours_env, late=st.integers(1, 23 * 3600))
@example(hours={14}, late=3600 + 300)
def test_a_late_run_still_buys_the_days_x_search(hours, late):
    h = min(hours)
    now = DAY.replace(hour=h) + timedelta(seconds=late)
    if now.date() != DAY.date():
        return
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("X_BREAKOUTS", "daily")
        mp.setenv("X_BREAKOUT_HOURS", ",".join(map(str, hours)))
        assert x_due(now, DAY - timedelta(days=1))


def _or_terms(query: str) -> list[str]:
    inside = query[query.index("(") + 1: query.index(")")]
    return [t.strip() for t in inside.split(" OR ")]


def _x_matches(term: str, text: str) -> bool:
    """How X recent search matches a bare word or a quoted phrase (case-insensitive, whole words)."""
    words = term.strip('"').split()
    return bool(re.search(r"(?<!\w)" + r"\W+".join(map(re.escape, words)) + r"(?!\w)", text, re.I))


EVERYDAY = ["travel", "agents", "chips", "potato", "startup", "bakery", "real", "estate", "insurance",
            "the", "sold", "new", "casino", "our", "local", "opened", "a", "fish", "and", "free", "secret"]


# f14ca02 / PR 26 finding 2: bare words like "agents", "chips" and "startup" pulled in non-tech posts.
@given(words=st.lists(st.sampled_from(EVERYDAY), min_size=3, max_size=14))
@example(words=["our", "travel", "agents", "sold", "potato", "chips", "at", "the", "bakery", "startup"])
def test_breakout_query_ignores_everyday_uses_of_tech_words(words):
    text = " ".join(words)
    hits = [t for t in _or_terms(x_breakouts.QUERY) if _x_matches(t, text)]
    assert not hits, (text, hits)


# ---------- From the labs (e5970b3, 85889e3, PR 24) ----------

class LabXS:
    """Fake X search over a fixed set of official posts, newest-and-busiest first like relevancy sort."""

    def __init__(self, posts):
        self.posts, self.calls = posts, []

    def search(self, query, since, max_results=25):
        handles = set(re.findall(r"from:(\w+)", query))
        self.calls.append((since, max_results))
        hits = [p for p in self.posts if p["handle"] in handles]
        return [{k: v for k, v in p.items() if k != "handle"} for p in hits[:max(10, min(100, max_results))]]

    def users(self, ids):
        return {}


class SaveConn:
    def __init__(self):
        self.ids = []

    def cursor(self):
        conn = self

        class Cur:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, sql, params=None):
                if params and "lab_posts" in sql:
                    conn.ids.append(params[0])
        return Cur()

    def commit(self):
        pass


def lab_post(i, handle):
    return {"id": str(i), "author_id": handle, "handle": handle,
            "text": f"Official update number {i}: a long enough post about what shipped today.",
            "likes": 10, "reposts": 1, "replies": 1, "links": [], "posted_at": DAY}


def run_labs(posts, now=DAY):
    xs, conn = LabXS(posts), SaveConn()
    authors = {h: Author(source="x", handle=h) for h in labs.LAB_ACCOUNTS}
    labs.run(conn, xs, Budget(0.0, 1000.0), now, lambda c, s, ids, n: {i: authors[i] for i in ids if i in authors},
             lambda *a: None)
    return xs, conn


LAB_HANDLES = list(labs.LAB_ACCOUNTS) if labs else ["AnthropicAI"]
platforms = [h for h in LAB_HANDLES if h not in ("AnthropicAI", "OpenAI", "OpenAIDevs", "GoogleDeepMind",
                                                        "AIatMeta", "xai", "MistralAI", "deepseek_ai",
                                                        "Alibaba_Qwen", "huggingface")]
ai_labs = [h for h in LAB_HANDLES if h not in platforms]


# e5970b3 / PR 24 finding 4: busy platform accounts (AWS, Microsoft, GitHub) filled all slots and
# pushed Anthropic or OpenAI posts out.
@settings(max_examples=60)
@given(n_platform=st.integers(0, 80), lab_handles=st.lists(st.sampled_from(ai_labs), min_size=1, max_size=15))
@example(n_platform=60, lab_handles=["AnthropicAI", "OpenAI"])
def test_platform_posts_cannot_crowd_out_ai_lab_posts(n_platform, lab_handles):
    busy = [lab_post(1000 + i, platforms[i % len(platforms)]) for i in range(n_platform)]
    lab = [lab_post(i, h) for i, h in enumerate(lab_handles)]
    _, conn = run_labs(busy + lab)                       # platform posts rank first, as in the live run
    assert {p["id"] for p in lab} <= set(conn.ids)


# e5970b3 / PR 24 finding 1: a 24h window plus a late daily cron left a gap between runs.
@given(delays=st.lists(st.integers(0, 90 * 60), min_size=2, max_size=8))
@example(delays=[0, 3600])
def test_daily_lab_windows_leave_no_gap(delays):
    starts = [DAY + timedelta(days=i, seconds=d) for i, d in enumerate(delays)]
    windows = []
    for s in starts:
        xs, _ = run_labs([], now=s)
        windows.append(min(since for since, _ in xs.calls))
    for prev_start, since in zip(starts, windows[1:]):
        assert since <= prev_start


# 85889e3: a post returned by both searches was stored and counted twice.
@settings(max_examples=60)
@given(handles=st.lists(st.sampled_from(LAB_HANDLES), min_size=1, max_size=12))
def test_each_lab_post_is_stored_once(handles):
    posts = [lab_post(i, h) for i, h in enumerate(handles)]

    class Overlap(LabXS):
        def search(self, query, since, max_results=25):
            self.calls.append((since, max_results))
            return [{k: v for k, v in p.items() if k != "handle"} for p in self.posts]   # every search sees all

    xs, conn = Overlap(posts), SaveConn()
    authors = {h: Author(source="x", handle=h) for h in labs.LAB_ACCOUNTS}
    labs.run(conn, xs, Budget(0.0, 1000.0), DAY, lambda c, s, ids, n: {i: authors[i] for i in ids if i in authors},
             lambda *a: None)
    assert len(conn.ids) == len(set(conn.ids)) == len(posts)
