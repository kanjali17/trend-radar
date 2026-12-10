import { test } from "node:test";
import assert from "node:assert/strict";
import { changeOf, changed, followBadge, rollVisit, snapshotOf, sortTopics, summarize } from "./visits.ts";

const T0 = Date.parse("2026-12-09T08:00:00Z");
const H = 3600_000;
const t = (slug, rank, heat, legit = "too_early") => ({ slug, rank, heat_score: heat, legit });

test("rollVisit keeps one visit within 30 minutes and starts a new one after", () => {
  const a = snapshotOf([t("a", 1, 90)], T0);
  let s = rollVisit(null, a, T0);
  assert.equal(s.prev, null);
  s = rollVisit(s, snapshotOf([t("a", 2, 80)], T0 + 10 * 60_000), T0 + 10 * 60_000);
  assert.equal(s.prev, null);
  assert.equal(s.cur.at, a.at);                      // same visit, start time kept
  assert.equal(s.cur.topics.a.rank, 2);              // but the snapshot is updated
  s = rollVisit(s, snapshotOf([t("a", 1, 95), t("b", 2, 70)], T0 + 20 * H), T0 + 20 * H);
  assert.equal(s.prev.topics.a.rank, 2);
  assert.equal(s.cur.topics.b.rank, 2);
});

test("summary counts new, moved up and verdict changes", () => {
  const prev = snapshotOf([t("a", 1, 90, "verified"), t("b", 3, 50), t("c", 2, 60)], T0);
  const now = [t("b", 1, 95), t("a", 2, 88, "mixed"), t("d", 3, 40)];
  assert.deepEqual(summarize(prev, now), { added: 1, movedUp: 1, verdicts: 1, since: prev.at });
  assert.equal(summarize(null, now), null);
  assert.equal(changed(changeOf(prev, now[0])), true);
  assert.equal(changed(changeOf(prev, t("c", 2, 61))), false);
});

test("follow badges need a verdict change or a heat move of 15+", () => {
  const prev = snapshotOf([t("a", 1, 50, "too_early")], T0);
  assert.equal(followBadge(changeOf(prev, t("a", 1, 60, "too_early"))), null);
  assert.equal(followBadge(changeOf(prev, t("a", 1, 70, "too_early"))), "Heat ▲20");
  assert.equal(followBadge(changeOf(prev, t("a", 1, 30, "too_early"))), "Heat ▼20");
  assert.equal(followBadge(changeOf(prev, t("a", 1, 50, "verified"))), "Verdict changed");
  assert.equal(followBadge(changeOf(prev, t("z", 1, 50))), null);   // new topics get the NEW dot instead
});

test("rising sort orders by climb, top keeps rank order", () => {
  const xs = [{ rank: 1, heat_score: 90, rise: 2 }, { rank: 2, heat_score: 80, rise: 30 }, { rank: 3, heat_score: 70, rise: 30 }];
  assert.deepEqual(sortTopics(xs, "rising").map((x) => x.rank), [2, 3, 1]);
  assert.deepEqual(sortTopics(xs, "top").map((x) => x.rank), [1, 2, 3]);
});
