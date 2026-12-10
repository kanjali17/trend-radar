// Run: node --test lib/*.test.mjs   (Node >= 22.18 strips TypeScript types natively)
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  citedText, isCited, normalizeExplainer, stripInlineCites, numberInOrder, numberSources, presentClaimCheck, presentExplainer, shownAction,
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
  affects_source_ids: [11],
  action: "try",
  action_label: "Repo",
  action_url: "https://github.com/x/y",
  action_meta: "5 min",
  action_reason: null,
  action_source_ids: [],
  legit_verdict: "verified",
  legit_confidence: "high",
  legit_rows: [{ claim: "c", finding: "f", status: "ok", source_ids: [10, 11] }],
  takes: [
    { side: "bear", text: "meh", author: "a", source_id: 11 },
    { side: "bull", text: "wow", author: "b", source_id: 999 },
  ],
  timeline: [],
  glossary: [
    { term: "LoRA", definition: "A cheap fine-tune.", source_ids: [10] },
    { term: "MoE", definition: "Many experts.", source_ids: [10, 999] },
    { term: "KV", definition: "A cache." }, // generated before glossary terms were cited
  ],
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
    legit_rows: base.legit_rows, action: base.action, action_url: base.action_url, action_reason: null,
    action_source_ids: [], takes: base.takes, glossary: base.glossary };
  const r = presentExplainer(radarCols, num);
  assert.equal(r.verdict, presentExplainer(n1, num).verdict);
  assert.equal(r.action, presentExplainer(n1, num).action);
  assert.deepEqual(r.topTake, presentExplainer(n1, num).topTake);
  assert.deepEqual(r.glossary, n1.glossary);
  // Same for a Skip: the Radar selects action_source_ids, so both pages agree on it.
  const skip = { action: "skip", action_reason: "Niche.", action_source_ids: [10] };
  assert.equal(presentExplainer({ ...radarCols, ...skip }, num).action, normalizeExplainer({ ...base, ...skip }, num).action);
});

test("affects, the Skip reason and glossary terms show only when cited", () => {
  const p = presentExplainer(base, num);
  assert.equal(p.affects, "Python devs");
  assert.deepEqual(p.affectsIds, [11]);
  assert.deepEqual(p.glossary.map((g) => g.term), ["LoRA"]);
  for (const ids of [[], [999], [10, 13], null, undefined]) {
    const ex = { ...base, affects_source_ids: ids, action: "skip", action_reason: "Niche.", action_source_ids: ids };
    const q = presentExplainer(ex, num);
    assert.equal(q.affects, null);
    assert.deepEqual(q.affectsIds, []);
    assert.equal(q.actionReason, null);
    assert.equal(q.action, null); // the Skip goes with its reason
    const n = normalizeExplainer(ex, num);
    assert.equal(n.affects, null);
    assert.equal(n.action_reason, null);
    assert.equal(n.action, null);
  }
  const skip = presentExplainer({ ...base, action: "skip", action_reason: "Niche.", action_source_ids: [10, 12] }, num);
  assert.equal(skip.action, "skip");
  assert.deepEqual(skip.actionReasonIds, [10, 12]);
});

test("rows written before the cited-field columns existed count as uncited", () => {
  const old = { ...base };
  delete old.affects_source_ids;
  delete old.action_source_ids;
  const n = normalizeExplainer({ ...old, action: "skip", action_reason: "Niche.", glossary: [{ term: "KV", definition: "A cache." }] }, num);
  assert.equal(n.affects, null);
  assert.equal(n.action, null);
  assert.deepEqual(n.glossary, []);
  assert.equal(presentClaimCheck({ verdict: "checks_out", claim_rows: null, claim_summary: "A claim" }, num).claimSummary, null);
});

test("citedText and isCited", () => {
  assert.equal(isCited([10, 11], num), true);
  assert.equal(isCited([10, 13], num), false);
  assert.equal(isCited(null, num), false);
  assert.deepEqual(citedText("  ", [10], num), { text: null, ids: [] });
  assert.deepEqual(citedText("Devs", [10], num), { text: "Devs", ids: [10] });
});

test("claim check downgrades to unverified without a sourced row", () => {
  const bnum = numberInOrder([{ id: 5 }, { id: 6 }]);
  const row = (ids) => ({ claim: "c", finding: "f", status: "ok", source_ids: ids });
  assert.deepEqual(presentClaimCheck({ verdict: "checks_out", claim_rows: [row([5]), row([7])] }, bnum),
    { verdict: "checks_out", rows: [row([5])], claimSummary: null, claimSummaryIds: [] });
  assert.equal(presentClaimCheck({ verdict: "false", claim_rows: [row([7])] }, bnum).verdict, "unverified");
  assert.equal(presentClaimCheck({ verdict: "checks_out", claim_rows: null }, bnum).verdict, "unverified");
  assert.equal(presentClaimCheck({ verdict: null, claim_rows: [row([5])] }, bnum).verdict, "unverified");
});

test("claim summary shows only when cited", () => {
  const bnum = numberInOrder([{ id: 5 }, { id: 6 }]);
  const b = { verdict: "unverified", claim_rows: [], claim_summary: "A 3B model" };
  const p = presentClaimCheck({ ...b, claim_summary_source_ids: [5, 6] }, bnum);
  assert.equal(p.claimSummary, "A 3B model");
  assert.deepEqual(p.claimSummaryIds, [5, 6]);
  for (const ids of [[], [5, 7], null, undefined]) {
    const q = presentClaimCheck({ ...b, claim_summary_source_ids: ids }, bnum);
    assert.equal(q.claimSummary, null);
    assert.deepEqual(q.claimSummaryIds, []);
  }
});

test("stripInlineCites removes copied citation numbers but keeps other brackets", () => {
  assert.equal(stripInlineCites("Faster than Adam [1, 2]."), "Faster than Adam.");
  assert.equal(stripInlineCites("GPUs [3][4] and CPUs [1–2]."), "GPUs and CPUs.");
  assert.equal(stripInlineCites("x[i] and [beta]"), "x[i] and [beta]");
  assert.equal(stripInlineCites("Uses arr[0] and Tensor[3, 4] in [2024]"), "Uses arr[0] and Tensor[3, 4] in [2024]");
  assert.deepEqual(citedText("Narrow audience [1].", [10], num), { text: "Narrow audience.", ids: [10] });
  assert.deepEqual(citedText(" [1] ", [10], num), { text: null, ids: [] });
});
