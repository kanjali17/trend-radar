import { test } from "node:test";
import assert from "node:assert/strict";
import fc from "fast-check";
import { byImportance, MAX_BOOST } from "./foryou.ts";

const topic = (slug, importance, rank, must_know = false) => ({ slug, importance, heat_score: 0, rank, must_know });

test("a followed small story can't jump a much more important one", () => {
  const out = byImportance([
    { t: topic("small-follow", 30, 9), score: 5 },
    { t: topic("big-hint", 70, 2), score: 1 },
  ]);
  assert.deepEqual(out.map((e) => e.t.slug), ["big-hint", "small-follow"]);
});

test("between close stories, the stronger match comes first", () => {
  const out = byImportance([
    { t: topic("hint", 50, 3), score: 1 },
    { t: topic("pick", 45, 4), score: 4 },
  ]);
  assert.deepEqual(out.map((e) => e.t.slug), ["pick", "hint"]);
});

test("must-knows stay first whatever the match", () => {
  const out = byImportance([
    { t: topic("pick", 79, 2), score: 11 },
    { t: topic("must", 81, 1, true), score: 1 },
  ]);
  assert.equal(out[0].t.slug, "must");
});

test("property: a story more than 1.5x as important always comes first", () => {
  const entry = fc.record({
    t: fc.record({ slug: fc.string(), importance: fc.integer({ min: 1, max: 100 }), heat_score: fc.constant(0), rank: fc.nat(), must_know: fc.constant(false) }),
    score: fc.integer({ min: 0, max: 11 }),
  });
  fc.assert(
    fc.property(fc.array(entry, { minLength: 2, maxLength: 12 }), (entries) => {
      const out = byImportance(entries);
      for (let i = 0; i < out.length; i++)
        for (let j = i + 1; j < out.length; j++)
          assert.ok(!(out[j].t.importance > MAX_BOOST * out[i].t.importance), `${out[j].t.importance} placed below ${out[i].t.importance}`);
    }),
  );
});
