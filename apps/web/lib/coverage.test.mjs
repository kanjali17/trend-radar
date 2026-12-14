// Run: node --test lib/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { sourcesFromItems } from "./coverage.ts";

const it = (source, url, extra = {}) => ({ source, url, title: url, author: null, posted_at: "2026-12-14T10:00:00Z",
  score: null, comments: null, stars: null, ...extra });

test("a topic without an explainer still lists its own links, origin first, deduplicated", () => {
  const out = sourcesFromItems([
    it("hn", "https://news.ycombinator.com/item?id=1", { score: 300, comments: 120 }),
    it("rss", "https://openai.com/index/x/"),
    it("github", "https://github.com/a/b", { stars: 900 }),
    it("rss", "https://openai.com/index/x/"),
  ], 7);
  assert.deepEqual(out.map((s) => s.kind), ["origin", "primary", "discussion"]);
  assert.deepEqual(out.map((s) => s.id), [-1, -2, -3]);
  assert.equal(out[1].engagement, "900 stars");
  assert.equal(out[2].engagement, "120 comments");
  assert.equal(out[2].site, "Hacker News");
});
