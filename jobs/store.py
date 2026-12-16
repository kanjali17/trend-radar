"""Storage. The pipeline loads a window of state, computes, then saves a ChangeSet.

PostgresStore talks to Supabase Postgres directly (SUPABASE_DB_URL) so that a
whole cluster+score step commits in one transaction. MemoryStore backs dry runs
and tests with the same semantics (upsert by (source, external_id), unique slugs).
"""
from __future__ import annotations

import copy
import itertools
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Protocol

import numpy as np

from .models import Item, Topic

# Topics touched this recently are loaded even with no items in the scoring window, so a
# returning story rejoins its topic (centroid + link keys) and dead topics get rescored.
TOPIC_LOOKBACK_DAYS = 60
# Velocity compares against the heat from about one old 3-hour run ago, so a 10-minute schedule
# doesn't shrink every move to near zero. Topics younger than this compare with their first snapshot.
VELOCITY_WINDOW = timedelta(hours=3)


def baseline_heat(snapshots: list[tuple[datetime, float]], now: datetime) -> float | None:
    """The heat velocity is measured from: the latest snapshot at least VELOCITY_WINDOW old, else the earliest."""
    if not snapshots:
        return None
    old = [s for s in snapshots if s[0] <= now - VELOCITY_WINDOW]
    return max(old)[1] if old else min(snapshots)[1]

ITEM_FIELDS = ("source", "external_id", "url", "title", "body", "author", "author_followers",
               "likes", "reposts", "comments", "score", "stars", "views", "posted_at")


@dataclass
class State:
    items: dict[int, Item]
    assigned: dict[int, int]                 # item id -> topic id
    topics: dict[int, Topic]
    prev_heat: dict[int, float]              # topic id -> last snapshot heat
    slugs: set[str]
    past_items: dict[int, list[Item]] = field(default_factory=dict)   # topic id -> members outside the window


@dataclass
class NewTopic:
    topic: Topic
    item_ids: list[int]


@dataclass
class ChangeSet:
    now: datetime
    embeddings: dict[int, np.ndarray] = field(default_factory=dict)
    new_topics: list[NewTopic] = field(default_factory=list)
    memberships: list[tuple[int, int]] = field(default_factory=list)   # (topic id, item id)
    topic_updates: list[Topic] = field(default_factory=list)
    merges: list[tuple[int, int]] = field(default_factory=list)       # (kept topic id, dropped topic id)


class Store(Protocol):
    def upsert_items(self, items: list[Item], now: datetime) -> int: ...
    def load_state(self, now: datetime, window_days: int) -> State: ...
    def save_embeddings(self, embeddings: dict[int, np.ndarray]) -> None: ...
    def apply(self, changes: ChangeSet) -> None: ...
    def start_job(self, job: str, now: datetime) -> int: ...
    def finish_job(self, run_id: int, ok: bool, items_fetched: int, error: str | None) -> None: ...
    def rank_importance(self, now: datetime) -> dict: ...


def _vec(value) -> np.ndarray | None:
    """pgvector returns a Vector object (or ndarray, depending on version)."""
    if value is None:
        return None
    if hasattr(value, "to_numpy"):
        value = value.to_numpy()
    return np.asarray(value, dtype=np.float32)


def _in_window(it: Item, since: datetime) -> bool:
    t = it.fetched_at or it.posted_at
    return t is not None and t >= since


class MemoryStore:
    def __init__(self):
        self.items: dict[int, Item] = {}
        self.by_key: dict[tuple[str, str], int] = {}
        self.topics: dict[int, Topic] = {}
        self.topic_items: set[tuple[int, int]] = set()
        self.snapshots: list[tuple[int, datetime, float]] = []
        self.job_runs: list[dict] = []
        self._ids = itertools.count(1)
        self._topic_ids = itertools.count(1)

    def upsert_items(self, items: list[Item], now: datetime) -> int:
        for it in items:
            it = copy.copy(it)
            it.fetched_at = now
            existing_id = self.by_key.get(it.key)
            if existing_id is None:
                it.id = next(self._ids)
                self.items[it.id] = it
                self.by_key[it.key] = it.id
            else:
                old = self.items[existing_id]
                for f in ITEM_FIELDS:
                    setattr(old, f, getattr(it, f))
                old.fetched_at = now
        return len(items)

    def load_state(self, now: datetime, window_days: int) -> State:
        since = now - timedelta(days=window_days)
        items = {i: copy.copy(it) for i, it in self.items.items() if _in_window(it, since)}
        assigned = {iid: tid for tid, iid in self.topic_items if iid in items}
        by_topic: dict[int, list[tuple[datetime, float]]] = {}
        for tid, taken_at, heat in self.snapshots:
            by_topic.setdefault(tid, []).append((taken_at, heat))
        prev = {tid: baseline_heat(snaps, now) for tid, snaps in by_topic.items()}
        recent = now - timedelta(days=TOPIC_LOOKBACK_DAYS)
        topic_ids = set(assigned.values()) | {
            t.id for t in self.topics.values() if t.updated_at and t.updated_at >= recent}
        past: dict[int, list[Item]] = {}
        for tid, iid in sorted(self.topic_items):
            if tid in topic_ids and iid not in items:
                past.setdefault(tid, []).append(copy.copy(self.items[iid]))
        return State(items, assigned, {t: copy.copy(self.topics[t]) for t in topic_ids},
                     prev, {t.slug for t in self.topics.values()}, past)

    def save_embeddings(self, embeddings: dict[int, np.ndarray]) -> None:
        for iid, vec in embeddings.items():
            self.items[iid].embedding = vec

    def apply(self, changes: ChangeSet) -> None:
        taken = {t.slug for t in self.topics.values()}
        for nt in changes.new_topics:
            if nt.topic.slug in taken:
                raise ValueError(f"duplicate slug {nt.topic.slug}")
            nt.topic.id = next(self._topic_ids)
            taken.add(nt.topic.slug)
            self.topics[nt.topic.id] = copy.copy(nt.topic)
            self.topic_items.update((nt.topic.id, iid) for iid in nt.item_ids)
            self.snapshots.append((nt.topic.id, changes.now, nt.topic.heat_score))
        self.topic_items.update(changes.memberships)
        for keep, drop in changes.merges:
            moved = {(t, i) for t, i in self.topic_items if t == drop}
            self.topic_items -= moved
            self.topic_items.update((keep, i) for _, i in moved)
            self.topics[drop].hidden = True
            self.topics[drop].centroid = None     # never a clustering target again
        for t in changes.topic_updates:
            self.topics[t.id] = copy.copy(t)
            self.snapshots.append((t.id, changes.now, t.heat_score))

    def start_job(self, job: str, now: datetime) -> int:
        self.job_runs.append({"job": job, "started_at": now})
        return len(self.job_runs)

    def finish_job(self, run_id: int, ok: bool, items_fetched: int, error: str | None,
                   cost_usd: float = 0.0) -> None:
        self.job_runs[run_id - 1].update(ok=ok, items_fetched=items_fetched, error=error, cost_usd=cost_usd)

    def rank_importance(self, now: datetime) -> dict:
        """Same as rank.run, over memory (no Signal voices here)."""
        from . import rank
        since = now - timedelta(days=rank.LOOKBACK_DAYS)
        members: dict[int, list[Item]] = {}
        for tid, iid in self.topic_items:
            members.setdefault(tid, []).append(self.items[iid])
        topics = [{"id": t.id, "name": t.name, "one_liner": t.one_liner, "first_seen": t.first_seen, "heat": t.heat_score}
                  for t in self.topics.values()
                  if t.visible and not t.hidden and (t.first_seen is None or t.first_seen <= now) and (
                      t.heat_score > 0 or any(
                          it.source not in ("github", "hf") and since <= (it.posted_at or it.fetched_at or now) <= now
                          for it in members.get(t.id, [])))]
        rows = rank.score(topics, members, {}, now)
        scored = {r["id"]: r for r in rows}
        for t in self.topics.values():
            r = scored.get(t.id)
            t.importance = r["importance"] if r else 0.0
            t.must_know = bool(r and r["parts"].must_know)
        return {"ranked": len(rows), "must_know": sum(r["parts"].must_know for r in rows)}

    def month_to_date_cost(self, since: datetime) -> float:
        return sum(r.get("cost_usd", 0.0) for r in self.job_runs if r["started_at"] >= since)


class PostgresStore:
    def __init__(self, dsn: str):
        import psycopg
        from pgvector.psycopg import register_vector

        # prepare_threshold=None: Supabase's transaction pooler can't hold prepared statements.
        self.conn = psycopg.connect(dsn, autocommit=False, prepare_threshold=None)
        register_vector(self.conn)

    def upsert_items(self, items: list[Item], now: datetime) -> int:
        cols = ", ".join(ITEM_FIELDS)
        placeholders = ", ".join(["%s"] * len(ITEM_FIELDS))
        updates = ", ".join(f"{c} = excluded.{c}" for c in ITEM_FIELDS if c not in ("source", "external_id"))
        sql = (f"insert into items ({cols}, fetched_at) values ({placeholders}, %s) "
               f"on conflict (source, external_id) do update set {updates}, fetched_at = excluded.fetched_at")
        with self.conn.cursor() as cur:
            cur.executemany(sql, [tuple(getattr(it, c) for c in ITEM_FIELDS) + (now,) for it in items])
        self.conn.commit()
        return len(items)

    def load_state(self, now: datetime, window_days: int) -> State:
        since = now - timedelta(days=window_days)
        with self.conn.cursor() as cur:
            cur.execute(
                f"select id, {', '.join(ITEM_FIELDS)}, fetched_at, embedding from items "
                f"where coalesce(fetched_at, posted_at) >= %s", (since,))
            items = {}
            for row in cur.fetchall():
                it = Item(**dict(zip(ITEM_FIELDS, row[1:1 + len(ITEM_FIELDS)])))
                it.id, it.fetched_at = row[0], row[-2]
                it.embedding = _vec(row[-1])
                items[it.id] = it
            ids = list(items)
            cur.execute("select item_id, topic_id from topic_items where item_id = any(%s)", (ids,))
            assigned = dict(cur.fetchall())
            cur.execute(
                "select id, slug, name, one_liner, category, first_seen, heat_score, velocity, status, "
                "source_count, interest_tags, centroid, updated_at, official, hidden from topics "
                "where id = any(%s) or updated_at >= %s",
                (list(set(assigned.values())), now - timedelta(days=TOPIC_LOOKBACK_DAYS)))
            topics = {}
            for r in cur.fetchall():
                topics[r[0]] = Topic(
                    id=r[0], slug=r[1], name=r[2], one_liner=r[3], category=r[4], first_seen=r[5],
                    heat_score=r[6] or 0.0, velocity=r[7] or 0.0, status=r[8], source_count=r[9] or 0,
                    interest_tags=list(r[10] or []),
                    centroid=_vec(r[11]),
                    updated_at=r[12], official=bool(r[13]), hidden=bool(r[14]))
            topic_ids = list(topics)
            cur.execute(
                "select ti.topic_id, i.source, i.external_id, i.url, i.title, left(i.body, 3000) "
                "from topic_items ti join items i on i.id = ti.item_id "
                "where ti.topic_id = any(%s) and not (i.id = any(%s))", (topic_ids, ids))
            past: dict[int, list[Item]] = {}
            for tid, *fields in cur.fetchall():
                past.setdefault(tid, []).append(Item(*fields))
            cur.execute(
                # Same rule as baseline_heat: latest snapshot at least VELOCITY_WINDOW old, else the earliest.
                "select distinct on (topic_id) topic_id, heat_score from snapshots where topic_id = any(%s) "
                "order by topic_id, taken_at > %s, "
                "case when taken_at <= %s then taken_at end desc nulls last, taken_at",
                (topic_ids, now - VELOCITY_WINDOW, now - VELOCITY_WINDOW))
            prev = dict(cur.fetchall())
            cur.execute("select slug from topics")
            slugs = {r[0] for r in cur.fetchall()}
        self.conn.commit()
        return State(items, assigned, topics, prev, slugs, past)

    def save_embeddings(self, embeddings: dict[int, np.ndarray]) -> None:
        with self.conn.cursor() as cur:
            cur.executemany("update items set embedding = %s where id = %s",
                            [(vec, iid) for iid, vec in embeddings.items()])
        self.conn.commit()

    def apply(self, changes: ChangeSet) -> None:
        now = changes.now
        with self.conn.transaction(), self.conn.cursor() as cur:
            # One pipelined batch per statement, not a round trip per topic: Supabase is ~40 ms away,
            # and a run touches hundreds of topics (see DECISIONS.md, "Batch the trends job's writes").
            new = [nt.topic for nt in changes.new_topics]
            if new:
                cur.executemany(
                    "insert into topics (slug, name, one_liner, category, first_seen, heat_score, velocity, "
                    "status, source_count, interest_tags, centroid, updated_at, official) "
                    "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id",
                    [(t.slug, t.name, t.one_liner, t.category, t.first_seen, t.heat_score, t.velocity,
                      t.status, t.source_count, t.interest_tags, t.centroid, now, t.official) for t in new],
                    returning=True)
                for t in new:
                    t.id = cur.fetchone()[0]
                    cur.nextset()
                cur.executemany(
                    "insert into topic_items (topic_id, item_id) values (%s, %s) on conflict do nothing",
                    [(nt.topic.id, iid) for nt in changes.new_topics for iid in nt.item_ids])
            cur.executemany(
                "insert into topic_items (topic_id, item_id) values (%s, %s) on conflict do nothing",
                changes.memberships)
            if changes.merges:
                # One story split across topics: the kept topic takes every item; the other is hidden.
                cur.executemany(
                    "insert into topic_items (topic_id, item_id) select %s, item_id from topic_items "
                    "where topic_id = %s on conflict do nothing", changes.merges)
                cur.executemany("delete from topic_items where topic_id = %s", [(d,) for _, d in changes.merges])
                cur.executemany("update topics set hidden = true, heat_score = 0, centroid = null, updated_at = %s where id = %s",
                                [(now, d) for _, d in changes.merges])
            cur.executemany(
                "update topics set slug=%s, name=%s, one_liner=%s, category=%s, heat_score=%s, velocity=%s, "
                "status=%s, source_count=%s, centroid=%s, updated_at=%s, official = official or %s, "
                # keep tags the explainer wrote; fill rule-based ones only when empty
                "interest_tags = case when cardinality(interest_tags) = 0 then %s else interest_tags end "
                "where id=%s",
                [(t.slug, t.name, t.one_liner, t.category, t.heat_score, t.velocity, t.status,
                  t.source_count, t.centroid, now, t.official, t.interest_tags, t.id) for t in changes.topic_updates])
            cur.executemany("insert into snapshots (topic_id, taken_at, heat_score) values (%s,%s,%s) "
                            "on conflict do nothing",
                            [(t.id, now, t.heat_score) for t in new + list(changes.topic_updates)])

    def rank_importance(self, now: datetime) -> dict:
        from . import rank
        return rank.run(self.conn, now)

    def started_within(self, job: str, now: datetime, window: timedelta) -> bool:
        """Whether `job` started a run, successful or not, in the `window` before `now`."""
        with self.conn.cursor() as cur:
            cur.execute("select exists (select 1 from job_runs where job = %s and started_at > %s and started_at <= %s)",
                        (job, now - window, now))
            (found,) = cur.fetchone()
        self.conn.commit()
        return found

    def start_job(self, job: str, now: datetime) -> int:
        with self.conn.cursor() as cur:
            cur.execute("insert into job_runs (job, started_at) values (%s, %s) returning id", (job, now))
            run_id = cur.fetchone()[0]
        self.conn.commit()
        return run_id

    def finish_job(self, run_id: int, ok: bool, items_fetched: int, error: str | None,
                   cost_usd: float = 0.0) -> None:
        self.conn.rollback()
        with self.conn.cursor() as cur:
            cur.execute(
                "update job_runs set finished_at = now(), ok = %s, items_fetched = %s, cost_usd = %s, "
                "error = %s where id = %s", (ok, items_fetched, round(cost_usd, 4), error, run_id))
        self.conn.commit()

    def month_to_date_cost(self, since: datetime) -> float:
        with self.conn.cursor() as cur:
            cur.execute("select coalesce(sum(cost_usd), 0) from job_runs where started_at >= %s", (since,))
            (total,) = cur.fetchone()
        self.conn.commit()
        return float(total)
