// Bug-regression properties for Radar ranking. Each test fails on the code before its fix (9b35f35).
// 93df8f5 replaced heat ranking with importance and removed the range toggle and fading section, so the
// range and section properties were retired; these two still hold for any ranking.
// Run: node --test lib/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import fc from "fast-check";
import * as r from "./radar.ts";

const H = 3600_000;
const NOW = Date.parse("2026-12-10T12:00:00Z");
const iso = (ms) => new Date(ms).toISOString();

// A topic with snapshots every 12h since it was first seen.
const topicArb = (id) => fc.record({
  heat: fc.integer({ min: 0, max: 100 }),
  ageH: fc.integer({ min: 1, max: 40 * 24 }),
  status: fc.constantFrom("rising", "peaking", "fading"),
  hs: fc.array(fc.integer({ min: 0, max: 100 }), { minLength: 1, maxLength: 80 }),
}).map(({ heat, ageH, status, hs }) => {
  const first = NOW - ageH * H;
  const spark = hs.map((h, i) => ({ t: iso(first + i * 12 * H), h })).filter((s) => Date.parse(s.t) <= NOW);
  return {
    id, slug: `t${id}`, name: `T${id}`, one_liner: null, category: "Tools", first_seen: iso(first),
    heat_score: heat, velocity: 0, status, source_count: 2, interest_tags: [], updated_at: iso(NOW),
    spark, legit: "too_early", action: null, topTake: null, glossaryTerms: [], importance: 0, must_know: false,
  };
});
const topicsArb = fc.integer({ min: 1, max: 12 }).chain((n) => fc.tuple(...Array.from({ length: n }, (_, i) => topicArb(i + 1))));
// rankTopics(topics, range, interests, now) before 93df8f5; rankTopics(topics, interests, now) since.
const rank = (ts) => (r.rankTopics.length >= 4 ? r.rankTopics(ts, "7d", [], NOW) : r.rankTopics(ts, [], NOW));
const isNew = (x) => (x.movement ? x.movement.kind === "new" : x.isNew);

const t = (id, heat, status, ageH, spark = []) => ({
  id, slug: `t${id}`, name: `T${id}`, one_liner: null, category: "Tools", first_seen: iso(NOW - ageH * H), heat_score: heat,
  velocity: 0, status, source_count: 2, interest_tags: [], updated_at: iso(NOW), spark, legit: "too_early", action: null,
  topTake: null, glossaryTerms: [], importance: 0, must_know: false,
});

test("heat_zero_topics_dropped (9b35f35): a topic with no heat and no importance is never ranked", () => {
  fc.assert(fc.property(topicsArb, (ts) => {
    for (const x of rank(ts)) assert.ok(x.heat_score > 0 || x.importance > 0, `empty topic ${x.slug} ranked`);
  }), { examples: [[[t(1, 0, "fading", 100)]]] });
});

test("new_badge_only_first_24h (9b35f35): NEW means first seen under 24 hours ago", () => {
  fc.assert(fc.property(topicsArb, (ts) => {
    for (const x of rank(ts)) {
      const young = NOW - Date.parse(x.first_seen) < 24 * H;
      assert.equal(isNew(x), young, `${x.slug} age ${(NOW - Date.parse(x.first_seen)) / H}h`);
    }
  }), { examples: [[[t(1, 60, "rising", 72, [{ t: iso(NOW - 70 * H), h: 10 }]), t(2, 40, "rising", 400, [{ t: iso(NOW - 300 * H), h: 50 }])]]] });
});
