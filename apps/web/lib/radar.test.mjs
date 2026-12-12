// Run: node --test lib/*.test.mjs   (Node >= 22.18 strips TypeScript types natively)
import { test } from "node:test";
import assert from "node:assert/strict";
import { rankTopics, scoreOf, whyOf } from "./radar.ts";

const H = 3600_000;
const NOW = Date.parse("2026-12-10T12:00:00Z");
const iso = (msAgo) => new Date(NOW - msAgo).toISOString();

function topic(id, importance, opts = {}) {
  return {
    id, slug: `t${id}`, name: `T${id}`, one_liner: null, category: "Tools", first_seen: iso(opts.age ?? 30 * 24 * H),
    heat_score: opts.heat ?? 50, velocity: 0, status: "peaking", source_count: 2, interest_tags: opts.tags ?? [],
    updated_at: iso(0), importance, must_know: opts.mustKnow ?? false, importance_parts: opts.parts ?? null,
    legit: "too_early", action: null, topTake: null, glossaryTerms: [],
  };
}

test("ranks by importance, must-knows first, drops dead topics", () => {
  const r = rankTopics([
    topic(1, 40), topic(2, 70), topic(3, 0, { heat: 0 }), topic(4, 60, { mustKnow: true }), topic(5, 0, { heat: 90 }),
  ], [], NOW);
  assert.deepEqual(r.map((t) => [t.id, t.rank]), [[4, 1], [2, 2], [1, 3], [5, 4]]);
});

test("topics scored before importance existed sort below scored ones", () => {
  assert.ok(scoreOf({ importance: 0, heat_score: 100 }) < scoreOf({ importance: 11, heat_score: 0 }));
});

test("NEW only in the first 24h; affects reflects chosen interests", () => {
  const r = rankTopics([topic(1, 10, { age: 2 * H, tags: ["python"] }), topic(2, 5, { age: 30 * H, tags: ["robotics"] })], ["python"], NOW);
  assert.deepEqual(r.map((t) => [t.isNew, t.affects]), [[true, true], [false, false]]);
});

test("why keeps up to three non-empty strings and ignores junk", () => {
  assert.deepEqual(whyOf({ importance_parts: { why: ["Official OpenAI news", "", 3, "Launch", "A", "B"] } }),
    ["Official OpenAI news", "Launch", "A"]);
  for (const p of [null, {}, { why: "Launch" }]) assert.deepEqual(whyOf({ importance_parts: p }), []);
});
