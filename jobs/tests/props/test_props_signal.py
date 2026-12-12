"""Bug-regression properties for the Signal job: X search, HN voices, stance labels, topic terms
and the run loop (jobs/fetchers/x_search.py, hn_voices.py, sentiment.py, run_signal.py).

Each test pins one bug we fixed; it fails on the code just before the fix and passes now.
Nothing here touches the network: HTTP goes through httpx.MockTransport, the database through fakes.
"""
import json
import re
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from hypothesis import assume, example, given, settings
from hypothesis import strategies as st

try:                                   # the Signal job came after the X/HN fetchers; keep their tests runnable alone
    from jobs import run_signal, sentiment
except ImportError:                    # pragma: no cover
    run_signal = sentiment = None
from jobs.budget import Budget
from jobs.fetchers import hn_voices, x_search
from jobs.voices import Author, Post

NOW = datetime(2026, 12, 12, 14, 0, tzinfo=timezone.utc)
OLD = NOW - timedelta(days=5 * 365)
SOLID = ("Ran the new 8B model on our eval set: 71% vs 64% for last month's release, "
         "but latency doubled on long contexts. Worth it for batch jobs, not for chat.")


def mock_client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


# ---------- X search (f96c1ef, PR 17) ----------

# f96c1ef: short model names like o3 or R1 were dropped from X queries (terms under 3 chars were cut).
@given(name=st.from_regex(r"[a-zA-Z][0-9]{1,2}", fullmatch=True))
@example(name="o3")
def test_short_model_names_stay_in_the_query(name):
    q = x_search.build_query(name, [])
    assert q is not None and q.startswith(f"({name}")


def _bare(q: str) -> str:
    return re.sub(r'"[^"]*"', "", q.replace(x_search.FILTERS, ""))


# f96c1ef: keywords like `lang:ja` (or $, #, @) acted as X search operators; they must be quoted.
@given(name=st.sampled_from(["GPT-6.3 Astra", "DeepSeek V4", "Theta"]),
       kws=st.lists(st.one_of(
           st.from_regex(r"[a-z]{2,6}:[a-z]{2,6}", fullmatch=True),
           st.from_regex(r"[$#@][A-Za-z]{3,8}", fullmatch=True),
           st.from_regex(r"[A-Za-z]{3,8}", fullmatch=True)), max_size=6))
@example(name="Theta", kws=["lang:ja"])
def test_keywords_cannot_act_as_search_operators(name, kws):
    q = x_search.build_query(name, kws)
    assert q is not None and len(q) <= x_search.QUERY_MAX
    assert not re.search(r"[:$#@]", _bare(q)), q


# f96c1ef: posts over 280 characters were cut; the full text and its links live in note_tweet.
@given(text=st.text(alphabet=st.characters(codec="utf-8", exclude_categories=["Cs", "Cc"]), min_size=281, max_size=2000),
       link=st.from_regex(r"https://arxiv\.org/abs/26\d{2}\.\d{5}", fullmatch=True))
def test_long_posts_keep_their_full_text_and_links(text, link):
    payload = {"data": [{"id": "1", "author_id": "7", "text": text[:280],
                         "note_tweet": {"text": text, "entities": {"urls": [{"expanded_url": link}]}}}]}
    [row] = x_search.parse_posts(payload)
    assert row["text"] == text and link in row["links"]


@contextmanager
def no_sleep():
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(time, "sleep", lambda *_: None)
        yield


# f96c1ef: no retry on 429 / 5xx, so one rate limit killed the topic.
@given(fails=st.lists(st.sampled_from([429, 500, 502, 503, 504]), min_size=1, max_size=2))
@example(fails=[429])
def test_rate_limits_and_server_errors_are_retried(fails):
    calls = iter(fails)

    def handler(req):
        code = next(calls, 200)
        body = {"data": [{"id": "1", "author_id": "7", "text": "hi"}]} if code == 200 else {}
        return httpx.Response(code, json=body)

    with no_sleep():
        xs = x_search.XSearch("t", client=mock_client(handler))
        assert len(xs.search("(Theta)", NOW - timedelta(days=1))) == 1


# f96c1ef: a start time in another time zone was sent as if it were UTC.
@given(since=st.datetimes(min_value=datetime(2026, 1, 1), max_value=datetime(2026, 12, 31),
                          timezones=st.sampled_from([timezone(timedelta(hours=h)) for h in range(-11, 13)])))
@example(since=datetime(2026, 12, 12, 9, 0, tzinfo=timezone(timedelta(hours=-5))))
def test_start_time_is_sent_in_utc(since):
    seen = {}

    def handler(req):
        seen.update(req.url.params)
        return httpx.Response(200, json={"data": []})

    x_search.XSearch("t", client=mock_client(handler)).search("(Theta)", since)
    assert seen["start_time"] == since.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# 70101ac / PR 19 finding 4: NUL bytes in X text made Postgres reject the topic save.
@given(text=st.text(min_size=1, max_size=200))
def test_x_posts_never_carry_nul_bytes(text):
    raw = [{"id": "1", "author_id": "7", "text": text + "\x00", "likes": 0, "reposts": 0, "replies": 0,
            "links": [], "posted_at": None}]
    [p] = x_search.to_posts(raw, {"7": Author(source="x", handle="a")})
    assert "\x00" not in p.text


# ---------- HN voices (f96c1ef, PR 17) ----------

@st.composite
def comment_trees(draw):
    n = draw(st.integers(2, 8))
    tops = list(range(100, 100 + n))                     # Algolia order: oldest first
    rank = draw(st.permutations(tops))                   # HN's ranked order (story.kids)
    children = []
    for t in tops:
        k = draw(st.integers(0, 3))
        replies = [{"id": t * 10 + j, "type": "comment", "author": f"r{t}{j}", "text": f"reply {t} {j}",
                    "children": []} for j in range(k)]
        children.append({"id": t, "type": "comment", "author": f"u{t}", "text": f"top {t}", "children": replies})
    return {"id": 1, "children": children}, list(rank)


def hn_client(tree, rank):
    def handler(req):
        if "algolia" in req.url.host:
            return httpx.Response(200, json=tree)
        return httpx.Response(200, json={"id": 1, "kids": rank})
    return mock_client(handler)


# f96c1ef: HN comments were read oldest first and depth first; they must follow HN's ranking,
# top-level comments first, then replies.
@given(data=comment_trees())
def test_hn_comments_follow_hn_ranking_breadth_first(data):
    tree, rank = data
    rows = hn_voices.comments(hn_client(tree, rank), "1")
    ids = [int(r["id"]) for r in rows]
    tops = [i for i in ids if i < 1000]
    assert tops == rank
    assert ids[:len(tops)] == tops


# f96c1ef: HN shortens long link text with "..."; links were read from that display text.
@given(path=st.from_regex(r"[a-z0-9]{30,80}", fullmatch=True))
@example(path="a" * 60)
def test_hn_links_come_from_hrefs_not_shortened_text(path):
    full = f"https://example.com/papers/{path}"
    text = f'Source: <a href="{full}" rel="nofollow">{full[:40]}...</a>'
    tree = {"id": 1, "children": [{"id": 5, "type": "comment", "author": "pg", "text": text, "children": []}]}
    rows = hn_voices.comments(hn_client(tree, [5]), "1")
    [p] = hn_voices.to_posts(rows, {"pg": Author(source="hn", handle="pg")})
    assert full in p.links


# ---------- Stance labels (70101ac, PR 19 finding 6) ----------

json_values = st.recursive(st.none() | st.booleans() | st.integers() | st.floats(allow_nan=False) | st.text(max_size=8),
                           lambda c: st.lists(c, max_size=4) | st.dictionaries(st.text(max_size=6), c, max_size=4),
                           max_leaves=12)


class ReplyLLM:
    enabled = True

    def __init__(self, text=None, error=None):
        self.text, self.error, self.calls = text, error, 0

    def respond(self, *a, **k):
        self.calls += 1
        if self.error:
            raise self.error
        return type("R", (), {"text": self.text})()


def hn_post(i, text=SOLID):
    a = Author(source="hn", handle=f"h{i}", karma=6000, created_at=OLD, bio="ML engineer")
    return Post(source="hn", external_id=str(i), url=f"https://news.ycombinator.com/item?id={i}", text=text, author=a)


# 70101ac: a reply like {"labels": 5} crashed the whole Signal run.
@given(labels=json_values, n=st.integers(1, 4))
@example(labels=5, n=1)
def test_malformed_stance_labels_never_crash(labels, n):
    posts = [hn_post(i) for i in range(n)]
    out = sentiment.label(ReplyLLM(json.dumps({"labels": labels})), "Theta", None, posts)
    assert out is None or (len(out) == n and all(s in sentiment.STANCES + (None,) for s, _ in out))


# ---------- Topic terms (55f9232, ab630d6, PR 23) ----------

plain_word = st.from_regex(r"[A-Z][a-z]{2,9}", fullmatch=True)
version = st.sampled_from(["2.0", "V4", "3", "4.5", "v2"])


# 55f9232: plain capitalised words ("Universal", "Brain") and bare versions ("2.0") became X search terms,
# pulling unrelated posts whose authors each cost a paid profile read.
@given(parts=st.lists(st.one_of(plain_word, version), min_size=2, max_size=5))
@example(parts=["Universal", "Brain", "Model"])
def test_plain_words_and_versions_are_not_extra_terms(parts):
    name = " ".join(parts)
    assert run_signal.topic_terms(name) == [name]


BROAD = ["OpenAI", "ChatGPT", "GitHub", "YouTube", "iPhone", "DeepMind", "LinkedIn", "TikTok", "macOS",
         "JavaScript", "TypeScript", "PostgreSQL", "HuggingFace"]


# ab630d6 finding 1: CamelCase kept platform names like OpenAI, ChatGPT and GitHub as search terms.
@given(broad=st.sampled_from(BROAD), word=plain_word)
@example(broad="OpenAI", word="Agents")
def test_broad_platform_names_are_not_extra_terms(broad, word):
    terms = run_signal.topic_terms(f"{broad} {word}")
    assert broad not in terms[1:]


BROAD_LOWER = {w.lower() for w in BROAD} | {"openai", "xai", "arxiv"}
camel = st.from_regex(r"[A-Z][a-z]{2,6}[A-Z][a-z]{2,6}", fullmatch=True).filter(lambda w: w.lower() not in BROAD_LOWER)


# ab630d6 finding 2: possessives and curly apostrophes ("DeepSeek’s") made terms that could never match.
@given(name=camel, apos=st.sampled_from(["'", "’"]), word=plain_word)
@example(name="DeepSeek", apos="’", word="Paper")
def test_possessives_are_stripped_from_terms(name, apos, word):
    terms = run_signal.topic_terms(f"{name}{apos}s {word}")
    assert name in terms[1:]
    assert not any(re.search(r"['’]s$", t) for t in terms[1:])


# ab630d6 finding 3: the topic name kept quotes and brackets that build_query strips,
# so the search and the topic-mention screen looked for different strings.
@given(words_=st.lists(plain_word, min_size=1, max_size=4), quote=st.sampled_from(['"', "“", "”", "(", ")"]))
@example(words_=["Theta"], quote="“")
def test_topic_name_is_the_string_x_searches(words_, quote):
    name = " ".join(f"{quote}{w}{quote}" for w in words_)
    first = run_signal.topic_terms(name)[0]
    assert not re.search(r'["()“”]', first)


# ---------- The run loop (70101ac, PR 19) ----------

class FakeCursor:
    def __init__(self, log):
        self.log = log

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, *a, **k):
        self.log.append("execute")

    def fetchall(self):
        return []

    def fetchone(self):
        return (None,)


class FakeConn:
    def __init__(self):
        self.log = []

    def cursor(self):
        return FakeCursor(self.log)

    def commit(self):
        self.log.append("commit")

    def rollback(self):
        self.log.append("rollback")


class FakeXS:
    """Bills like X: per post on search, per profile on users. `fail_users` topics raise after the search was billed."""

    def __init__(self, fail_on=(), per_search=25):
        self.spent, self._recorded, self.fail_on, self.per_search, self.topic = 0.0, 0.0, set(fail_on), per_search, 0

    @property
    def spent_unrecorded(self):
        return self.spent - self._recorded

    def take_unrecorded(self):
        amount, self._recorded = self.spent - self._recorded, self.spent
        return amount

    def search(self, query, since, max_results=25):
        self.topic += 1
        n = max(10, min(100, max_results))
        self.spent += n * x_search.PRICE_POST
        return [{"id": f"{self.topic}-{i}", "author_id": f"{self.topic}-{i}", "text": SOLID, "likes": 0, "reposts": 0,
                 "replies": 0, "links": [], "posted_at": NOW} for i in range(n)]

    def users(self, ids):
        if self.topic in self.fail_on:
            raise RuntimeError("X API 503")
        self.spent += len(ids) * x_search.PRICE_USER
        return {i: Author(source="x", handle=f"a{i}", followers=100) for i in ids}


def run_with(n_topics, xs, llm, budget, save_fails=False, hn=True):
    conn, saved = FakeConn(), []

    def save_topic(conn_, topic_id, day, kept, labels, receipt, seen):
        if save_fails:
            raise RuntimeError("save failed")
        saved.append((topic_id, kept, labels))
        return sentiment.mood([(v.credibility, s) for (_, v), (s, _) in zip(kept, labels)])

    def save_authors(conn_, source, authors, now):
        conn_.log.append("save_authors")

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(run_signal, "pick_topics", lambda c, n: [{"id": i, "name": f"Theta{i}", "one_liner": None}
                                                            for i in range(1, n_topics + 1)])
        mp.setattr(run_signal, "hn_story_ids", lambda c, t: [])
        mp.setattr(run_signal, "hn_posts", lambda *a: [hn_post(100 + i) for i in range(2)] if hn else [])
        mp.setattr(run_signal, "cached_authors", lambda *a: {})
        mp.setattr(run_signal, "save_authors", save_authors)
        mp.setattr(run_signal, "save_topic", save_topic)
        mp.setattr(run_signal, "X_PER_TOPIC", 25)
        mp.setattr(run_signal.x_search, "XSearch", lambda bearer, client=None: xs)
        if hasattr(run_signal, "labs"):
            mp.setattr(run_signal.labs, "run", lambda *a, **k: 0)
        run_signal.run(conn, llm, budget, "bearer", NOW)
    return conn, saved


def big_budget():
    return Budget(0.0, 1000.0)


# 70101ac finding 2: X spend was lost when X failed partway through a topic.
@given(n=st.integers(1, 5), fail_on=st.sets(st.integers(1, 5)))
@example(n=1, fail_on={1})
@settings(max_examples=40)
def test_every_x_dollar_billed_is_recorded(n, fail_on):
    xs, budget = FakeXS(fail_on), big_budget()
    run_with(n, xs, None, budget)
    assert budget.spent == pytest.approx(xs.spent)


# 70101ac finding 2: when X failed for a topic, its HN voices were thrown away too.
@given(n=st.integers(1, 4), fail_on=st.sets(st.integers(1, 4), min_size=1))
@example(n=1, fail_on={1})
@settings(max_examples=40)
def test_hn_voices_survive_an_x_failure(n, fail_on):
    _, saved = run_with(n, FakeXS(fail_on), None, big_budget())
    assert {t for t, _, _ in saved} == set(range(1, n + 1))


# 70101ac finding 3: the budget was checked once per run with a 60%-new-authors estimate,
# so a run where every author was new could overspend the per-run cap.
@given(n=st.integers(1, 6), cap=st.floats(0.3, 2.5))
@example(n=4, cap=1.2)
@settings(max_examples=40)
def test_x_spend_never_exceeds_the_run_cap(n, cap):
    budget = Budget(0.0, 1000.0, run_cap=cap)
    run_with(n, FakeXS(), None, budget)
    assert budget.spent <= cap + 1e-9


# 70101ac finding 4: paid X profiles were rolled back along with a failed topic save.
@given(n=st.integers(1, 4))
@example(n=1)
@settings(max_examples=40)
def test_paid_profiles_are_committed_before_the_topic_save(n):
    conn, _ = run_with(n, FakeXS(), None, big_budget(), save_fails=True)
    log = [e for e in conn.log if e != "execute"]
    for i, e in enumerate(log):
        if e == "save_authors":
            rest = log[i + 1:]
            assert "commit" in rest and ("rollback" not in rest or rest.index("commit") < rest.index("rollback"))


# 70101ac finding 5: a failed or useless LLM reply overwrote the day's mood with zeros (all labels None).
@given(n=st.integers(1, 4), reply=st.sampled_from(["error", "{}", '{"labels": []}', "no json here",
                                                   '{"labels": [{"n": 1, "stance": "positive", "quote": "not in the post at all"}]}']))
@example(n=1, reply="error")
@settings(max_examples=40)
def test_mood_is_never_overwritten_with_zeros(n, reply):
    llm = ReplyLLM(error=RuntimeError("429")) if reply == "error" else ReplyLLM(reply)
    _, saved = run_with(n, None, llm, big_budget())
    assert saved
    for _, kept, labels in saved:
        assume(kept)
        assert any(s is not None for s, _ in labels)


# 70101ac finding 1: a rate-limited LLM was retried on every topic, pushing the run past its timeout.
@given(n=st.integers(2, 6))
@example(n=3)
@settings(max_examples=40)
def test_llm_is_not_called_again_after_it_fails(n):
    llm = ReplyLLM(error=RuntimeError("429 rate limited"))
    run_with(n, None, llm, big_budget())
    assert llm.calls == 1
