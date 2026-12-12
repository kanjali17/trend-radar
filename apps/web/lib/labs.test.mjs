import { test } from "node:test";
import assert from "node:assert/strict";
import { companyCounts, forCompanies, labText } from "./labs.ts";

const p = (company, posted_at, id = posted_at) => ({ external_id: id, company, handle: "h", url: "u", text: "t", links: [], likes: 0, reposts: 0, replies: 0, posted_at });

test("no picks shows every company, newest first", () => {
  const out = forCompanies([p("OpenAI", "2026-12-12T01:00:00Z"), p("Anthropic", "2026-12-12T05:00:00Z")], []);
  assert.deepEqual(out.map((x) => x.company), ["Anthropic", "OpenAI"]);
});

test("picks filter to the reader's companies", () => {
  const out = forCompanies([p("OpenAI", "2026-12-12T01:00:00Z"), p("Anthropic", "2026-12-12T05:00:00Z")], ["OpenAI"]);
  assert.deepEqual(out.map((x) => x.company), ["OpenAI"]);
});

test("company counts follow the fixed order", () => {
  const out = companyCounts([p("Google", "a"), p("Anthropic", "b"), p("Google", "c"), p("Somebody", "d")]);
  assert.deepEqual(out, [{ company: "Anthropic", n: 1 }, { company: "Google", n: 2 }, { company: "Somebody", n: 1 }]);
});

test("t.co links are dropped from the text", () => {
  assert.equal(labText("New model today https://t.co/abc123\n\n\n\nmore"), "New model today\n\nmore");
});
