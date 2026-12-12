from datetime import datetime, timedelta, timezone

from jobs import creators, score
from jobs.budget import Budget
from jobs.explain import build_sources
from jobs.fetchers import x_search
from jobs.links import keys_for
from jobs.tests.conftest import mk
from jobs.voices import Author

NOW = datetime(2026, 12, 12, 9, 30, tzinfo=timezone.utc)


def author(handle, followers=500_000):
    return Author(source="x", handle=handle, followers=followers)


def raw(pid, aid, text, links=(), likes=900):
    return {"id": pid, "author_id": aid, "text": text, "likes": likes, "reposts": 80, "replies": 40,
            "links": list(links), "posted_at": NOW - timedelta(hours=3)}


def test_groups_cover_every_creator_once_and_fit_the_query_limit():
    gs = creators.groups()
    assert sorted(h for g in gs for h in g) == sorted(creators.CREATORS)
    assert all(len(creators.build_query(g)) <= x_search.QUERY_MAX for g in gs)
    assert all("-is:retweet -is:reply" in creators.build_query(g) for g in gs)


def test_each_listed_hour_buys_one_search_once():
    hours = [1, 9, 17]
    assert creators.due_slot(NOW.replace(hour=0), None, hours) is None
    assert creators.due_slot(NOW, None, hours) == 1
    assert creators.due_slot(NOW, NOW.replace(hour=9, minute=5), hours) is None      # duplicate dispatch: no double pay
    assert creators.due_slot(NOW.replace(hour=12), NOW.replace(hour=2), hours) == 1  # late run still fetches
    yesterday = NOW - timedelta(days=1)
    assert [h for h in range(24) if creators.due_slot(NOW.replace(hour=h), yesterday, hours) is not None] == list(range(1, 24))


def test_rotation_reaches_every_group_within_two_days():
    gs, slots = 3, 3
    seen = {creators.group_for(NOW + timedelta(days=d), s, gs, slots) for d in range(2) for s in range(slots)}
    assert seen == set(range(gs))
    seen = {creators.group_for(NOW + timedelta(days=d), s, 4, 1) for d in range(4) for s in range(1)}
    assert seen == set(range(4))


def test_default_spend_fits_under_the_x_cap(monkeypatch):
    monkeypatch.delenv("X_CREATOR_POSTS", raising=False)
    monkeypatch.delenv("X_CREATOR_HOURS", raising=False)
    posts_per_month = creators.posts_per_run() * len(creators.run_hours()) * 30
    assert posts_per_month * x_search.PRICE_POST <= 5.0        # plus about $0.50 of profiles a month
    monkeypatch.setenv("X_CREATOR_POSTS", "5000")
    assert creators.posts_per_run() == 100
    monkeypatch.setenv("X_CREATOR_POSTS", "nope")
    assert creators.posts_per_run() == 10


def test_only_listed_real_accounts_become_items():
    authors = {"1": author("karpathy"), "2": author("karpathy_fan"), "3": author("simonw", followers=40)}
    posts = [raw("10", "1", "Trying the new open weights model today, the evals look real https://t.co/x",
                 ["https://github.com/acme/fastthing"]),
             raw("11", "2", "Impersonating someone famous with a very long hype post about AI"),
             raw("12", "3", "A squatted handle with almost no followers posting about AI")]
    [it] = creators.to_items(posts, authors)
    assert (it.source, it.external_id, it.author) == ("x", "10", "karpathy")
    assert it.url == "https://x.com/karpathy/status/10"
    assert "t.co" not in it.title
    assert "gh:acme/fastthing" in keys_for(it)                 # merges with the repo and its HN thread


def test_bare_links_are_dropped():
    assert creators.to_items([raw("10", "1", "🔥 https://t.co/x")], {"1": author("karpathy")}) == []


def test_creator_posts_alone_never_make_a_topic_visible():
    a = mk("x", "1", "New model is out", author="karpathy", likes=5000)
    b = mk("x", "2", "New model is out, thoughts", author="simonw", likes=3000)
    assert score.source_families([a, b]) == 1                   # two creators are still one source
    hn = mk("hn", "9", "New model", body="https://example.com/launch", score=300, comments=120)
    assert score.source_families([a, hn]) == 2                  # a creator plus HN is two


def test_creator_posts_are_discussion_never_evidence_or_origin():
    early = mk("x", "1", "It is out", hours_ago=10, author="karpathy", likes=5000, reposts=10, comments=3,
               body="It is out https://openai.com/index/launch")
    blog = mk("rss", "b", "Launch", hours_ago=2, author="OpenAI", url="https://openai.com/index/launch")
    rows = build_sources([early, blog])
    origin = [r for r in rows if r.kind == "origin"]
    xs = [r for r in rows if r.kind == "x_post"]
    assert origin and origin[0].url == blog.url
    assert len(xs) == 1 and not xs[0].evidence and xs[0].author == "@karpathy"
    assert "Andrej Karpathy" in xs[0].text


class FakeXS:
    def __init__(self, posts, users):
        self.posts, self._users, self.spent, self._rec = posts, users, 0.0, 0.0
        self.searches = 0

    def search(self, q, since, n):
        self.searches += 1
        self.spent += len(self.posts) * x_search.PRICE_POST
        return self.posts

    def users(self, ids):
        self.spent += len(ids) * x_search.PRICE_USER
        return {i: self._users[i] for i in ids}

    @property
    def spent_unrecorded(self):
        return self.spent - self._rec

    def take_unrecorded(self):
        a, self._rec = self.spent - self._rec, self.spent
        return a


class FakeConn:
    def commit(self):
        pass


def test_fetch_records_spend_and_respects_the_budget():
    xs = FakeXS([raw("10", "1", "A real post about a new open weights model release today")], {"1": author("karpathy")})
    saved = {}
    budget = Budget(month_to_date=0.0, limit=50.0)
    items = creators.fetch(xs, budget, NOW, ("karpathy",), lambda c, s, ids, n: {},
                           lambda c, s, a, n: saved.update(a), FakeConn())
    assert [i.author for i in items] == ["karpathy"] and "1" in saved
    assert abs(budget.spent - (x_search.PRICE_POST + x_search.PRICE_USER)) < 1e-9
    broke = Budget(month_to_date=49.99, limit=50.0)
    xs2 = FakeXS(xs.posts, xs._users)
    assert creators.fetch(xs2, broke, NOW, ("karpathy",), None, None, FakeConn()) == []
    assert xs2.searches == 0
