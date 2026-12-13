// Run: node --test lib/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { sourcesLabel } from "./format.ts";

test("an official lab post on one source says so instead of '1 sources'", () => {
  assert.equal(sourcesLabel({ source_count: 1, official: true }), "Official post, waiting for a second source");
  assert.equal(sourcesLabel({ source_count: 3, official: true }, true), "3 independent sources");
  assert.equal(sourcesLabel({ source_count: 2 }), "2 sources");
});
