// Run: node --test lib/*.test.mjs   (Node >= 22.18 strips TypeScript types natively)
import { test } from "node:test";
import assert from "node:assert/strict";
import { movementOf, parseRange, rankTopics } from "./radar.ts";

const H = 3600_000;
const NOW = Date.parse("2026-12-10T12:00:00Z");
const iso = (msAgo) => new Date(NOW - msAgo).toISOString();

function topic(id, heat, opts = {}) {
  return {
    id, slug: `t${id}`, name: `T${id}`, one_liner: null, category: "Tools", first_seen: iso(opts.age ?? 30 * 24 * H),
    heat_score: heat, velocity: 0, status: opts.status ?? "peaking", source_count: 2, interest_tags: opts.tags ?? [],
    updated_at: iso(0), spark: opts.spark ?? [], legit: "too_early", action: null, topTake: null, glossaryTerms: [],
  };
}

test("parseRange accepts known values only", () => {
  assert.equal(parseRange("24h"), "24h");
  assert.equal(parseRange("30d"), "30d");
  for (const v of [null, undefined, "", "1y", "constructor", "__proto__"]) assert.equal(parseRange(v), "7d");
});

test("movement: NEW only within 24h of first_seen", () => {
  assert.deepEqual(movementOf(iso(2 * H), 5, 1, NOW), { kind: "new" });
  assert.deepEqual(movementOf(iso(25 * H), undefined, 1, NOW), { kind: "same", n: 0 });
  assert.deepEqual(movementOf(iso(25 * H), 4, 1, NOW), { kind: "up", n: 3 });
  assert.deepEqual(movementOf(iso(25 * H), 1, 3, NOW), { kind: "down", n: 2 });
  assert.deepEqual(movementOf(iso(25 * H), 2, 2, NOW), { kind: "same", n: 0 });
});

test("rankTopics drops heat-0, ranks contiguously (fading last), compares with range start", () => {
  const spark = (prev) => [{ t: iso(8 * 24 * H), h: prev }, { t: iso(1 * H), h: 0 }];
  const topics = [
    topic(1, 90, { spark: spark(10) }),               // prev rank 3 → now 1: ▲2
    topic(2, 0),                                      // dropped
    topic(3, 70, { status: "fading", spark: spark(80) }),
    topic(4, 50, { spark: spark(60) }),               // prev rank 2 → now 2: –
    topic(5, 40, { age: 3 * H }),                     // NEW
  ];
  const r = rankTopics(topics, "7d", [], NOW);
  assert.deepEqual(r.map((t) => [t.id, t.rank]), [[1, 1], [4, 2], [5, 3], [3, 4]]);
  assert.deepEqual(r[0].movement, { kind: "up", n: 2 });
  assert.deepEqual(r[1].movement, { kind: "same", n: 0 });
  assert.deepEqual(r[2].movement, { kind: "new" });
  assert.deepEqual(r[3].movement, { kind: "down", n: 3 });
});

test("unknown range behaves like the default instead of marking everything NEW", () => {
  const topics = [topic(1, 80, { spark: [{ t: iso(8 * 24 * H), h: 50 }] }), topic(2, 60, { spark: [{ t: iso(8 * 24 * H), h: 70 }] })];
  const bad = rankTopics(topics, "bogus", [], NOW);
  assert.deepEqual(bad.map((t) => t.movement.kind), ["up", "down"]);
  assert.deepEqual(bad, rankTopics(topics, "7d", [], NOW));
});

test("affects reflects chosen interests", () => {
  const r = rankTopics([topic(1, 10, { tags: ["python"] }), topic(2, 5, { tags: ["robotics"] })], "24h", ["python"], NOW);
  assert.deepEqual(r.map((t) => t.affects), [true, false]);
});
