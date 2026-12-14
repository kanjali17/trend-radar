import { test } from "node:test";
import assert from "node:assert/strict";
import { applyHidden, hide, MAX_HIDDEN, parseHidden, similarTo, unhide, wordsOf } from "./hidden.ts";
import { mergeValue } from "./merge.ts";

const story = (slug, name, rank, extra = {}) => ({ slug, name, one_liner: null, rank, must_know: false, ...extra });

test("a dismissed story disappears and the next one moves up into its place", () => {
  const radar = [story("a", "Alpha robotics arm", 1), story("b", "Kernel scheduler patch", 2), story("c", "Postgres vector index", 3)];
  const out = applyHidden(radar, hide({}, radar[0], 1));
  assert.deepEqual(out.map((t) => t.slug), ["b", "c"]);
  // The shared rank stays, so the last-visit diff doesn't see everyone moving up.
  assert.deepEqual(out.map((t) => t.rank), [2, 3]);
});

test("stories like a dismissed one sink below the rest", () => {
  const radar = [
    story("ace", "ACE-Step 1.5 music model", 1),
    story("audio", "Stable Audio small music models", 2),
    story("rust", "Rust compiler speedup", 3),
  ];
  const out = applyHidden(radar, hide({}, radar[0], 1));
  assert.deepEqual(out.map((t) => t.slug), ["rust", "audio"]);
});

test("dismissing one OpenAI story doesn't sink every OpenAI story", () => {
  const map = hide({}, story("x", "OpenAI launches new image model", 1), 1);
  assert.equal(similarTo(story("y", "OpenAI model for agents", 2), map), false);
});

test("must-know stories are never pushed down", () => {
  const radar = [story("m1", "Music generation benchmark", 1), story("m2", "Music generation lawsuit", 2, { must_know: true })];
  const out = applyHidden([radar[1], story("z", "Unrelated compiler", 2)], hide({}, radar[0], 1));
  assert.equal(out[0].slug, "m2");
});

test("undo brings the story back", () => {
  const radar = [story("a", "Alpha", 1), story("b", "Beta", 2)];
  const map = unhide(hide({}, radar[0], 1), "a");
  assert.deepEqual(applyHidden(radar, map).map((t) => t.slug), ["a", "b"]);
});

test("the list keeps only the newest dismissals", () => {
  let map = {};
  for (let i = 0; i < MAX_HIDDEN + 5; i++) map = hide(map, story(`s${i}`, `Story ${i}`, i), i);
  assert.equal(Object.keys(map).length, MAX_HIDDEN);
  assert.ok(!("s0" in map) && `s${MAX_HIDDEN + 4}` in map);
});

test("a corrupt stored value hides nothing", () => {
  assert.deepEqual(parseHidden("oops"), {});
  assert.deepEqual(parseHidden([1, 2]), {});
  assert.deepEqual(parseHidden({ a: { at: "x", words: [1, "music"] } }), { a: { at: 0, words: ["music"] } });
});

test("generic words don't count as what a story is about", () => {
  assert.deepEqual(wordsOf({ name: "OpenAI releases new open model", one_liner: null }), []);
  assert.deepEqual(wordsOf({ name: "Music models", one_liner: null }), ["music"]);
});

test("signing in keeps dismissals from both devices", () => {
  const merged = mergeValue("tr.hidden", { a: { at: 1, words: [] } }, { b: { at: 2, words: [] } });
  assert.deepEqual(Object.keys(merged).sort(), ["a", "b"]);
});

test("a dismissed story's one-liner doesn't sink unrelated stories", () => {
  const ace = story("ace", "ACE-Step 1.5 music model", 1, {
    one_liner: "Open music generation model that runs on consumer GPUs with faster inference and training code for developers",
  });
  const map = hide({}, ace, 1);
  for (const name of ["Fast inference engine for Mac", "Training run costs", "Developers survey 2026", "Consumer GPU prices fall", "Image generation model"])
    assert.equal(similarTo(story("x", name, 2), map), false, name);
  assert.equal(similarTo(story("y", "Stable Audio small music models", 2), map), true);
});

test("a variant name like Flash doesn't make two model families similar", () => {
  const map = hide({}, story("ace", "ACE-Music-V1-Flash", 1), 1);
  assert.equal(similarTo(story("ds", "DeepSeek-v4.1-Flash", 2), map), false);
  assert.equal(similarTo(story("sa", "Stable Audio music model", 3), map), true);
});

test("words that became generic later stop matching old dismissals", () => {
  const old = { ace: { at: 1, words: ["music", "flash"] } };
  assert.equal(similarTo(story("ds", "DeepSeek-v4.1-Flash", 2), old), false);
});
