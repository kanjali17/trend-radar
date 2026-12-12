"""Property checks for clustering invariants (docs/invariants.md, K1-K3)."""
import numpy as np
from hypothesis import given, settings, strategies as st

from jobs.cluster import ExistingTopic, NewItem, cluster

KEYS = ["gh:a/b", "gh:c/d", "arxiv:1", "hf:m"]
vecs = st.lists(st.floats(-1, 1, allow_nan=False, width=32), min_size=3, max_size=3).filter(
    lambda v: sum(x * x for x in v) > 1e-3).map(lambda v: np.array(v, dtype=np.float32))
keysets = st.sets(st.sampled_from(KEYS), max_size=2)


@st.composite
def scenes(draw):
    n_topics = draw(st.integers(0, 3))
    topics = [ExistingTopic(100 + i, draw(vecs), draw(keysets)) for i in range(n_topics)]
    n_items = draw(st.integers(1, 7))
    items = [NewItem(i, draw(vecs), draw(keysets)) for i in range(n_items)]
    return items, topics, draw(st.sampled_from([0.5, 0.75, 0.9]))


def placement(r):
    where = {iid: ("topic", tid) for iid, tid in r.assignments.items()}
    for n, g in enumerate(r.new_groups):
        for iid in g:
            assert iid not in where, "item placed twice"
            where[iid] = ("new", n)
    return where


@settings(max_examples=400, deadline=None)
@given(scenes())
def test_every_item_placed_exactly_once(scene):
    items, topics, th = scene
    where = placement(cluster(items, topics, th))
    assert set(where) == {i.id for i in items}


@settings(max_examples=400, deadline=None)
@given(scenes())
def test_shared_link_key_means_same_topic(scene):
    """K2. Counterexample before the fix: item A matched topic T by embedding while item B, the same
    repo in other words, started its own topic, so one repo showed up as two trends."""
    items, topics, th = scene
    where = placement(cluster(items, topics, th))
    for a in items:
        for b in items:
            if a.keys & b.keys:
                assert where[a.id] == where[b.id], (a.id, b.id)


@settings(max_examples=400, deadline=None)
@given(scenes())
def test_key_known_to_a_topic_joins_an_existing_topic(scene):
    items, topics, th = scene
    r = cluster(items, topics, th)
    known = {k for t in topics for k in t.keys}
    for it in items:
        if it.keys & known:
            assert it.id in r.assignments


def test_counterexample_same_repo_split():
    t = ExistingTopic(1, np.array([1.0, 0, 0]), set())
    a = NewItem(10, np.array([1.0, 0.05, 0]), {"gh:foo/bar"})
    b = NewItem(11, np.array([0, 0, 1.0]), {"gh:foo/bar"})
    r = cluster([a, b], [t], 0.75)
    assert r.assignments == {10: 1, 11: 1} and r.new_groups == []
