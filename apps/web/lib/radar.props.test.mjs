// Bug-regression properties for Radar ranking. Each test fails on the code before its fix (9b35f35).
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
    spark, legit: "too_early", action: null, topTake: null, glossaryTerms: [],
  };
});
const topicsArb = fc.integer({ min: 1, max: 12 }).chain((n) => fc.tuple(...Array.from({ length: n }, (_, i) => topicArb(i + 1))));
const range = fc.constantFrom("24h", "7d", "30d");

const t = (id, heat, status, ageH, spark = []) => ({
  id, slug: `t${id}`, name: `T${id}`, one_liner: null, category: "Tools", first_seen: iso(NOW - ageH * H), heat_score: heat,
  velocity: 0, status, source_count: 2, interest_tags: [], updated_at: iso(NOW), spark, legit: "too_early", action: null,
  topTake: null, glossaryTerms: [],
});

test("heat_zero_topics_dropped (9b35f35): no topic with heat 0 is ranked", () => {
  fc.assert(fc.property(topicsArb, range, (ts, rg) => {
    for (const x of r.rankTopics(ts, rg, [], NOW)) assert.ok(x.heat_score > 0, `heat-0 topic ${x.slug} ranked`);
  }), { examples: [[[t(1, 0, "fading", 100)], "7d"]] });
});

test("ranks_contiguous_per_section (9b35f35): active topics take ranks 1..N and fading ones continue after", () => {
  fc.assert(fc.property(topicsArb, range, (ts, rg) => {
    const out = r.rankTopics(ts, rg, [], NOW);
    assert.deepEqual(out.map((x) => x.rank), out.map((_, i) => i + 1));
    const firstFading = out.findIndex((x) => x.status === "fading");
    if (firstFading >= 0) assert.ok(out.slice(firstFading).every((x) => x.status === "fading"), "a fading topic outranks an active one");
  }), { examples: [[[t(1, 90, "fading", 100), t(2, 50, "rising", 100)], "7d"]] });
});

test("new_badge_only_first_24h (9b35f35): NEW means first seen under 24 hours ago, whatever the range", () => {
  fc.assert(fc.property(topicsArb, range, (ts, rg) => {
    for (const x of r.rankTopics(ts, rg, [], NOW)) {
      const young = NOW - Date.parse(x.first_seen) < 24 * H;
      assert.equal(x.movement.kind === "new", young, `${x.slug} age ${(NOW - Date.parse(x.first_seen)) / H}h: ${x.movement.kind}`);
    }
  }), { examples: [[[t(1, 60, "rising", 72, [{ t: iso(NOW - 70 * H), h: 10 }]), t(2, 40, "rising", 400, [{ t: iso(NOW - 300 * H), h: 50 }])], "7d"]] });
});

test("unknown_range_falls_back (9b35f35): an unknown range ranks exactly like the 7d default", () => {
  fc.assert(fc.property(topicsArb, fc.constantFrom("1y", "", "90d", "all"), (ts, bad) => {
    assert.deepEqual(r.rankTopics(ts, bad, [], NOW), r.rankTopics(ts, "7d", [], NOW));
  }));
});

// Found by this property, still open: RadarView passes ?range= straight to rankTopics without parseRange,
// and RANGE_MS["__proto__"] / RANGE_MS["constructor"] are not nullish, so the start time becomes NaN.
// Marked todo so it reports without failing CI until the fix lands.
test("inherited_key_range_falls_back: ?range=__proto__ or constructor ranks like 7d", { todo: "open bug: RadarView skips parseRange" }, () => {
  fc.assert(fc.property(topicsArb, fc.constantFrom("__proto__", "constructor", "toString"), (ts, bad) => {
    assert.deepEqual(r.rankTopics(ts, bad, [], NOW), r.rankTopics(ts, "7d", [], NOW));
  }));
});
