// Run: node --test lib/*.test.mjs   (Node >= 22.18 strips TypeScript types natively)
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  baselineFor, diffSince, diffSummary, followBadge, followChanges, hasChanges, nextVisit, seedSeen, sinceLabel, VISIT_GAP_MS,
} from "./visits.ts";

const H = 3600_000;
const NOW = Date.parse("2026-12-10T12:00:00Z");
const e = (slug, heat_score, legit = "too_early", rank = null) => ({ slug, heat_score, legit, rank });

test("first visit: no baseline, nothing to show", () => {
  assert.equal(baselineFor(null, NOW), null);
  const s = nextVisit(null, [e("a", 50, "mixed", 1)], NOW);
  assert.equal(s.baseline, null);
  assert.deepEqual(s.topics, { a: { heat: 50, legit: "mixed", rank: 1 } });
});

test("returning after more than an hour compares with the previous visit, and keeps it during this visit", () => {
  const before = nextVisit(null, [e("a", 50, "mixed", 1), e("b", 40, "too_early", 2)], NOW - 20 * H);
  const back = nextVisit(before, [e("b", 70, "verified", 1), e("a", 50, "mixed", 2), e("c", 30, "too_early", 3)], NOW);
  assert.equal(back.baseline.at, NOW - 20 * H);
  // A reload 10 minutes later still compares with the same baseline.
  const reload = nextVisit(back, [e("b", 70, "verified", 1)], NOW + 10 * 60_000);
  assert.deepEqual(reload.baseline, back.baseline);
  // Dismissed (baseline cleared) stays dismissed within the visit.
  assert.equal(baselineFor({ ...back, baseline: null }, NOW + 30 * 60_000), null);
});

test("coming back within the gap is the same visit, with no baseline", () => {
  const s = nextVisit(null, [e("a", 50, "mixed", 1)], NOW - VISIT_GAP_MS + 60_000);
  assert.equal(baselineFor(s, NOW), null);
});

test("diffSince counts new, moved up and verdict changes", () => {
  const base = { at: NOW - 30 * H, topics: { a: { heat: 50, legit: "mixed", rank: 1 }, b: { heat: 40, legit: "too_early", rank: 3 } } };
  const d = diffSince(base, [e("b", 70, "verified", 1), e("a", 50, "mixed", 2), e("c", 30, "too_early", 3), e("z", 5, "too_early", null)]);
  assert.equal(d.newCount, 1);
  assert.equal(d.upCount, 1);
  assert.equal(d.verdictCount, 1);
  assert.deepEqual(d.changes.b, [{ kind: "up", n: 2 }, { kind: "verdict", from: "too_early", to: "verified" }]);
  assert.deepEqual(d.changes.c, [{ kind: "new" }]);
  assert.equal(d.changes.a, undefined, "moved down is not flagged");
  assert.equal(d.changes.z, undefined, "unranked (fading) topics are not counted as new");
  assert.equal(diffSummary(d), "1 new, 1 moved up, 1 verdict changed");
  assert.ok(hasChanges(d));
  assert.ok(!hasChanges(diffSince(base, [e("a", 50, "mixed", 1)])));
});

test("sinceLabel: weekday and hour within a week, date before", () => {
  const tue4pm = Date.parse("2026-12-08T16:00:00Z");
  assert.equal(sinceLabel(tue4pm, NOW, "UTC"), "Tue 4 PM");
  assert.equal(sinceLabel(Date.parse("2026-12-01T09:00:00Z"), NOW, "UTC"), "Dec 1");
});

test("followChanges: heat moved by more than 15 or verdict changed", () => {
  const seen = {
    a: { heat: 50, legit: "mixed", at: 0 },
    b: { heat: 50, legit: "mixed", at: 0 },
    c: { heat: 50, legit: "mixed", at: 0 },
    d: { heat: 80, legit: "mixed", at: 0 },
  };
  const topics = [e("a", 65, "mixed"), e("b", 66, "mixed"), e("c", 52, "verified"), e("d", 60, "mixed"), e("x", 99, "verified")];
  const ch = followChanges(["a", "b", "c", "d", "x"], seen, topics);
  assert.deepEqual(Object.keys(ch).sort(), ["b", "c", "d"], "exactly 15 is not enough; unseen x gets no badge");
  assert.equal(followBadge(ch.b), "More important now");
  assert.equal(followBadge(ch.c), "Verdict changed");
  assert.equal(followBadge(ch.d), "Quieter now");
  assert.deepEqual(followChanges(["a"], seen, []), {}, "followed topic off the radar: no badge");
});

test("seedSeen adds missing followed topics only", () => {
  const seen = { a: { heat: 10, legit: "mixed", at: 1 } };
  const next = seedSeen(["a", "b", "gone"], seen, [e("a", 90, "verified"), e("b", 42.4, "too_early")], NOW);
  assert.deepEqual(next, { a: seen.a, b: { heat: 42, legit: "too_early", at: NOW } });
  assert.equal(seedSeen(["a"], seen, [e("a", 90)], NOW), null);
});

test("malformed stored state is ignored", () => {
  assert.equal(baselineFor({ seenAt: "x" }, NOW), null);
  assert.equal(baselineFor({ seenAt: NOW, topics: {}, baseline: { at: 1, topics: [] } }, NOW), null);
  assert.deepEqual(baselineFor({ seenAt: NOW - 2 * H, topics: null }, NOW), { at: NOW - 2 * H, topics: {} });
  assert.deepEqual(followChanges(["a"], null, [e("a", 1)]), {});
});
