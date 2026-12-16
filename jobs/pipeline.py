"""Cluster + score: turns a loaded State into a ChangeSet. No I/O here."""
from __future__ import annotations

import logging
from datetime import datetime

from . import importance, score
from .cluster import ExistingTopic, NewItem, centroid_of, cluster
from .embed import Embedder
from .links import keys_for
from .models import Item, Topic
from .naming import categorize, guess_interests, name_topic, slugify
from .store import ChangeSet, NewTopic, State

log = logging.getLogger(__name__)


def compute(state: State, embedder: Embedder, threshold: float, now: datetime) -> ChangeSet:
    changes = ChangeSet(now=now)

    # 1. Embed anything new.
    missing = [it for it in state.items.values() if it.embedding is None]
    if missing:
        vecs = embedder.embed([it.embed_text() for it in missing])
        for it, vec in zip(missing, vecs):
            it.embedding = vec
            changes.embeddings[it.id] = vec

    norm = score.normalized_engagement(list(state.items.values()))
    keys = {iid: keys_for(it) for iid, it in state.items.items()}

    # 2. Cluster unassigned items against existing topics.
    members: dict[int, list[Item]] = {tid: [] for tid in state.topics}
    for iid, tid in state.assigned.items():
        if tid in members:
            members[tid].append(state.items[iid])
    topic_keys = {tid: set().union(*(keys[m.id] for m in members[tid]),
                                   *(keys_for(p) for p in state.past_items.get(tid, [])))
                  for tid in state.topics}
    merged = merge_duplicates(state.topics, members, topic_keys)
    for keep, drop in merged:
        changes.merges.append((keep, drop))
    dropped = {drop for _, drop in merged}

    existing = []
    for tid, topic in state.topics.items():
        if tid in dropped:
            continue
        centroid = topic.centroid
        if centroid is None and members[tid]:
            centroid = centroid_of([m.embedding for m in members[tid]])
        if centroid is None:
            continue
        existing.append(ExistingTopic(tid, centroid, topic_keys[tid]))

    unassigned = [NewItem(it.id, it.embedding, keys[it.id])
                  for iid, it in sorted(state.items.items()) if iid not in state.assigned]
    result = cluster(unassigned, existing, threshold)
    for iid, tid in result.assignments.items():
        members[tid].append(state.items[iid])
        changes.memberships.append((tid, iid))

    # 3. Refresh existing topics; build new ones.
    taken = set(state.slugs)
    heat_inputs: dict[int | str, tuple[list[Item], Topic]] = {}
    for tid, topic in state.topics.items():
        if tid in dropped:
            continue
        items = members[tid]
        if not items:
            if topic.heat_score > 0 or topic.status == "rising":   # went quiet: decay once, then leave it
                topic.heat_score = 0.0
                topic.velocity, topic.status = score.velocity_and_status(0.0, state.prev_heat.get(tid))
                topic.updated_at = now
                changes.topic_updates.append(topic)
            continue
        topic.centroid = centroid_of([m.embedding for m in items])
        was_visible = topic.visible
        topic.source_count = max(topic.source_count, score.source_families(items))
        topic.official = topic.official or importance.official_post(items, topic.name, topic.one_liner)
        if not was_visible:
            # Still a candidate (or just became visible): refresh its name from all members.
            name, one_liner = name_topic(items, norm)
            if name != topic.name:
                topic.slug = slugify(name, taken)
            topic.name, topic.one_liner = name, one_liner
            topic.category = categorize(items, name, one_liner)
        heat_inputs[tid] = (items, topic)

    for n, group in enumerate(result.new_groups):
        items = [state.items[i] for i in group]
        name, one_liner = name_topic(items, norm)
        topic = Topic(
            slug=slugify(name, taken),
            name=name,
            one_liner=one_liner,
            category=categorize(items, name, one_liner),
            first_seen=min((score.activity_time(i) or now) for i in items),
            source_count=score.source_families(items),
            centroid=centroid_of([i.embedding for i in items]),
            official=importance.official_post(items, name, one_liner),
        )
        changes.new_topics.append(NewTopic(topic, group))
        heat_inputs[f"new{n}"] = (items, topic)

    # 4. Heat: percentile rank of heat_raw among visible, active topics.
    raw = {}
    for key, (items, topic) in heat_inputs.items():
        raw[key] = score.topic_heat(items, norm, now).heat_raw
    reference = [raw[k] for k, (_, t) in heat_inputs.items() if t.visible and raw[k] > 0]
    heats = score.percentile_scores(raw, reference)
    for key, (items, topic) in heat_inputs.items():
        if not topic.interest_tags:
            topic.interest_tags = guess_interests(items, topic.category, topic.name, topic.one_liner)
        topic.heat_score = heats[key]
        prev = state.prev_heat.get(topic.id) if topic.id is not None else None
        topic.velocity, topic.status = score.velocity_and_status(topic.heat_score, prev)
        topic.updated_at = now
        if topic.id is not None:
            changes.topic_updates.append(topic)
    return changes


def merge_duplicates(topics: dict[int, Topic], members: dict[int, list[Item]],
                     topic_keys: dict[int, set[str]]) -> list[tuple[int, int]]:
    """Existing topics that hold the same company's launch post for the same product (a shared
    `product:` key, see links.product_key) are one story: the oldest topic keeps every item, and the
    others are hidden. Moves members and keys in place; returns (kept id, dropped id) pairs."""
    by_key: dict[str, list[int]] = {}
    for tid in sorted(topics):
        for k in topic_keys.get(tid, ()):
            # Hidden topics (judged off-topic, or merged away) never take part.
            if k.startswith("product:") and members.get(tid) and not topics[tid].hidden:
                by_key.setdefault(k, []).append(tid)
    root = {tid: tid for tid in topics}

    def find(t: int) -> int:
        while root[t] != t:
            t = root[t]
        return t
    for tids in by_key.values():
        for t in tids[1:]:
            a, b = find(tids[0]), find(t)
            if a != b:
                root[max(a, b)] = min(a, b)
    pairs = []
    for tid in sorted(topics):
        keep = find(tid)
        if keep != tid:
            members[keep].extend(members[tid])
            members[tid] = []
            topic_keys[keep] |= topic_keys.pop(tid, set())
            topics[tid].hidden = True
            topics[tid].centroid = None     # so later items can't cluster into the hidden topic
            pairs.append((keep, tid))
            log.info("merged duplicate topic %s into %s", topics[tid].slug, topics[keep].slug)
    return pairs
