// Run: node --test lib/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { breakoutBadge, isQuestion } from "./question.ts";

const hn = (title, body = null) => ({ source: "hn", title, body });

test("an Ask HN question with no link shows as a question, not as unverified", () => {
  // Dec 13 audit: "Ask HN: Technical books for learning AI?" sat on the rail labelled Unverified.
  assert.equal(breakoutBadge("unverified", hn("Ask HN: Technical books for learning AI?", "Looking for books")), "question");
});

test("a link post or a question title on a link stays a claim", () => {
  assert.equal(isQuestion(hn("Dario Amodei wants to destroy open LLMs through the TRACE Act?", "https://example.com/a")), false);
  assert.equal(isQuestion(hn("Ask HN: is this real?", "https://example.com/paper")), false);
  assert.equal(isQuestion({ source: "x", title: null, body: "Ask HN: hello" }), false);
});

test("a checked verdict is never replaced", () => {
  assert.equal(breakoutBadge("checks_out", hn("Ask HN: anyone tried X?")), "checks_out");
  assert.equal(breakoutBadge("false", hn("Ask HN: anyone tried X?")), "false");
});
