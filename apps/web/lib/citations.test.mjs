// Run: node --test lib/*.test.mjs   (Node >= 22.18 strips TypeScript types natively)
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  normalizeExplainer, numberInOrder, numberSources, presentClaimCheck, presentExplainer, shownAction,
} from "./citations.ts";

const sources = [
  { id: 10, kind: "primary" },
  { id: 11, kind: "discussion" },
  { id: 12, kind: "origin" },
  { id: 13, kind: "bogus" }, // unknown kind: never numbered, so never a valid citation
];
const { num, ordered } = numberSources(sources);

const base = {
  topic_id: 1,
  summary: [{ text: "It is a thing.", source_ids: [10] }],
  eli5: null,
  affects: "Python devs",
  action: "try",
  action_label: "Repo",
  action_url: "https://github.com/x/y",
  action_meta: "5 min",
  action_reason: null,
  legit_verdict: "verified",
  legit_confidence: "high",
  legit_rows: [{ claim: "c", finding: "f", status: "ok", source_ids: [10, 11] }],
  takes: [
    { side: "bear", text: "meh", author: "a", source_id: 11 },
    { side: "bull", text: "wow", author: "b", source_id: 999 },
  ],
  timeline: [],
  glossary: [],
  related_topic_ids: [],
  generated_at: "2026-12-01T00:00:00Z",
};

test("numberSources orders by group and skips unknown kinds", () => {
  assert.deepEqual(ordered.map((s) => s.id), [12, 10, 11]);
  assert.deepEqual(num, { 12: 1, 10: 2, 11: 3 });
});

test("verdict survives only with a sourced legit row", () => {
  assert.equal(presentExplainer(base, num).verdict, "verified");
  const unsourced = { ...base, legit_rows: [{ claim: "c", finding: "f", status: "ok", source_ids: [10, 13] }] };
  assert.equal(presentExplainer(unsourced, num).verdict, "too_early");
  assert.equal(presentExplainer(unsourced, num).confidence, null);
  assert.equal(presentExplainer({ ...base, legit_rows: [{ claim: "c", finding: "f", status: "ok", source_ids: [] }] }, num).verdict, "too_early");
  assert.equal(presentExplainer({ ...base, legit_verdict: "nonsense" }, num).verdict, "too_early");
  assert.equal(presentExplainer(null, num).verdict, "too_early");
});

test("topTake only from takes whose source exists (bull preferred)", () => {
  assert.equal(presentExplainer(base, num).topTake.text, "meh");
  const both = { ...base, takes: [...base.takes, { side: "bull", text: "yes", author: "c", source_id: 12 }] };
  assert.equal(presentExplainer(both, num).topTake.text, "yes");
  assert.equal(presentExplainer({ ...base, takes: [base.takes[1]] }, num).topTake, null);
});

test("action needs a link (try/read), a reason (skip) and a sourced summary", () => {
  assert.equal(presentExplainer(base, num).action, "try");
  assert.equal(shownAction({ ...base, action_url: null }, true), null);
  assert.equal(shownAction({ ...base, action_url: "javascript:alert(1)" }, true), null);
  assert.equal(shownAction({ ...base, action: "read" }, true), "read");
  assert.equal(shownAction({ ...base, action: "skip", action_reason: "" }, true), null);
  assert.equal(shownAction({ ...base, action: "skip", action_reason: "Niche." }, true), "skip");
  assert.equal(presentExplainer({ ...base, summary: [{ text: "x", source_ids: [999] }] }, num).action, null);
});

test("normalizeExplainer is idempotent and agrees with presentExplainer", () => {
  const n1 = normalizeExplainer(base, num);
  const n2 = normalizeExplainer(n1, num);
  assert.deepEqual(n2, n1);
  const p = presentExplainer(base, num);
  assert.equal(n1.legit_verdict, p.verdict);
  assert.equal(n1.action, p.action);
  assert.deepEqual(n1.takes, p.takes);
  // Radar-style projection (fewer columns, same sources) gives the same answer as the trend page.
  const radarCols = { topic_id: 1, summary: base.summary, legit_verdict: base.legit_verdict, legit_confidence: "high",
    legit_rows: base.legit_rows, action: base.action, action_url: base.action_url, action_reason: null, takes: base.takes };
  const r = presentExplainer(radarCols, num);
  assert.equal(r.verdict, presentExplainer(n1, num).verdict);
  assert.equal(r.action, presentExplainer(n1, num).action);
  assert.deepEqual(r.topTake, presentExplainer(n1, num).topTake);
});

test("claim check downgrades to unverified without a sourced row", () => {
  const bnum = numberInOrder([{ id: 5 }, { id: 6 }]);
  const row = (ids) => ({ claim: "c", finding: "f", status: "ok", source_ids: ids });
  assert.deepEqual(presentClaimCheck({ verdict: "checks_out", claim_rows: [row([5]), row([7])] }, bnum),
    { verdict: "checks_out", rows: [row([5])] });
  assert.equal(presentClaimCheck({ verdict: "false", claim_rows: [row([7])] }, bnum).verdict, "unverified");
  assert.equal(presentClaimCheck({ verdict: "checks_out", claim_rows: null }, bnum).verdict, "unverified");
  assert.equal(presentClaimCheck({ verdict: null, claim_rows: [row([5])] }, bnum).verdict, "unverified");
});
