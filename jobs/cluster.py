"""Assign items to topics.

1. A new item joins an existing topic if they share a link key (same repo, paper
   or model) or if its embedding is within `threshold` cosine of the topic centroid.
2. Leftover new items are grouped among themselves: average-linkage agglomerative
   clustering on cosine distance, then groups that share a link key are merged.
   Each group becomes a new candidate topic.

Pure functions only; the pipeline handles storage.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .embed import normalize


@dataclass
class NewItem:
    id: int
    vec: np.ndarray
    keys: set[str]


@dataclass
class ExistingTopic:
    id: int
    centroid: np.ndarray
    keys: set[str] = field(default_factory=set)


@dataclass
class ClusterResult:
    assignments: dict[int, int]          # item id -> existing topic id
    new_groups: list[list[int]]          # item ids per new topic


class _UnionFind:
    def __init__(self, n: int):
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def _agglomerate(vecs: np.ndarray, threshold: float) -> list[int]:
    """Average-linkage clustering; returns a label per row."""
    n = len(vecs)
    if n == 1:
        return [0]
    from sklearn.cluster import AgglomerativeClustering

    model = AgglomerativeClustering(
        n_clusters=None,
        metric="cosine",
        linkage="average",
        distance_threshold=1.0 - threshold,
    )
    return list(model.fit_predict(vecs))


def _key_groups(items: list[NewItem]) -> list[list[NewItem]]:
    """New items that share a link key, directly or through a chain, in first-seen order."""
    uf = _UnionFind(len(items))
    first_with_key: dict[str, int] = {}
    for idx, item in enumerate(items):
        for k in sorted(item.keys):
            if k in first_with_key:
                uf.union(idx, first_with_key[k])
            else:
                first_with_key[k] = idx
    groups: dict[int, list[NewItem]] = {}
    for idx, item in enumerate(items):
        groups.setdefault(uf.find(idx), []).append(item)
    return list(groups.values())


def cluster(new_items: list[NewItem], topics: list[ExistingTopic], threshold: float) -> ClusterResult:
    """Items that share a link key always land in the same topic: they are placed as one group."""
    assignments: dict[int, int] = {}
    leftovers: list[NewItem] = []

    key_to_topics: dict[str, list[int]] = {}
    for t in topics:
        for k in t.keys:
            key_to_topics.setdefault(k, []).append(t.id)
    by_id = {t.id: t for t in topics}
    centroids = normalize(np.stack([t.centroid for t in topics])) if topics else None
    topic_ids = [t.id for t in topics]

    for group in _key_groups(new_items):
        vecs = normalize(np.stack([i.vec.reshape(-1) for i in group]))
        linked = {tid for item in group for k in item.keys for tid in key_to_topics.get(k, [])}
        target = None
        if linked:
            mean = normalize(vecs.mean(axis=0, keepdims=True))[0]
            target = max(sorted(linked),
                         key=lambda tid: float(normalize(by_id[tid].centroid.reshape(1, -1))[0] @ mean))
        elif centroids is not None:
            sims = vecs @ centroids.T                   # members x topics
            i, j = np.unravel_index(int(np.argmax(sims)), sims.shape)
            if sims[i, j] >= threshold:
                target = topic_ids[j]
        if target is None:
            leftovers.extend(group)
        else:
            assignments.update((item.id, target) for item in group)
    order = {item.id: n for n, item in enumerate(new_items)}
    leftovers.sort(key=lambda item: order[item.id])

    if not leftovers:
        return ClusterResult(assignments, [])

    labels = _agglomerate(normalize(np.stack([i.vec for i in leftovers])), threshold)
    uf = _UnionFind(len(leftovers))
    first_with_label: dict[int, int] = {}
    first_with_key: dict[str, int] = {}
    for idx, (item, label) in enumerate(zip(leftovers, labels)):
        if label in first_with_label:
            uf.union(idx, first_with_label[label])
        else:
            first_with_label[label] = idx
        for k in item.keys:
            if k in first_with_key:
                uf.union(idx, first_with_key[k])
            else:
                first_with_key[k] = idx

    groups: dict[int, list[int]] = {}
    for idx, item in enumerate(leftovers):
        groups.setdefault(uf.find(idx), []).append(item.id)
    return ClusterResult(assignments, sorted(groups.values(), key=lambda g: g[0]))


def centroid_of(vecs: list[np.ndarray]) -> np.ndarray:
    return normalize(np.mean(np.stack(vecs), axis=0, keepdims=True))[0]
