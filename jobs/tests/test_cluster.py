import numpy as np

from jobs.cluster import ExistingTopic, NewItem, cluster
from jobs.embed import normalize


def vec(*xs):
    v = np.zeros(384, dtype=np.float32)
    v[: len(xs)] = xs
    return normalize(v.reshape(1, -1))[0]


def test_joins_existing_topic_at_or_above_threshold():
    topic = ExistingTopic(10, vec(1, 0))
    near = NewItem(1, vec(1, 0.5), set())     # cos ~0.894
    far = NewItem(2, vec(0, 1), set())        # cos 0
    r = cluster([near, far], [topic], threshold=0.85)
    assert r.assignments == {1: 10}
    assert r.new_groups == [[2]]


def test_below_threshold_starts_candidate_topic():
    topic = ExistingTopic(10, vec(1, 0))
    item = NewItem(1, vec(1, 0.5), set())     # cos ~0.894
    r = cluster([item], [topic], threshold=0.9)
    assert r.assignments == {}
    assert r.new_groups == [[1]]


def test_shared_link_key_beats_embedding():
    topic = ExistingTopic(10, vec(1, 0), {"gh:acme/x"})
    item = NewItem(1, vec(0, 1), {"gh:acme/x"})
    assert cluster([item], [topic], threshold=0.75).assignments == {1: 10}


def test_new_items_group_by_similarity_and_keys():
    a = NewItem(1, vec(1, 0, 0), set())
    b = NewItem(2, vec(1, 0.1, 0), set())        # similar to a
    c = NewItem(3, vec(0, 0, 1), {"arxiv:1"})
    d = NewItem(4, vec(0, 1, 0), {"arxiv:1"})    # dissimilar to c but same paper
    e = NewItem(5, vec(0, 1, 1), set())          # cos 0.707 to c and d: stays alone at 0.75
    r = cluster([a, b, c, d, e], [], threshold=0.75)
    assert sorted(r.new_groups) == [[1, 2], [3, 4], [5]]
