// Bug-regression properties for the citation rules. Each test fails on the code before its fix.
// Run: node --test lib/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import fc from "fast-check";
import * as c from "./citations.ts";

// Sources 1..12 of real kinds; ids 13..15 are never numbered, so citing them is invalid.
const KINDS = ["origin", "primary", "discussion", "post", "x_post"];
const SOURCES = Array.from({ length: 12 }, (_, i) => ({ id: i + 1, kind: KINDS[i % KINDS.length] }));
const { num } = c.numberSources(SOURCES);
const cited = (ids) => Array.isArray(ids) && ids.length > 0 && ids.every((id) => num[id]);

const ids = fc.oneof(
  fc.constant(null), fc.constant(undefined), fc.constant([]),
  fc.array(fc.integer({ min: 1, max: 15 }), { minLength: 1, maxLength: 3 }),
);
const word = fc.constantFrom("model", "beats", "Adam", "on", "GPUs", "x", "fast", "paper", "2.8x");
// A copied citation marker the model writes into prose, e.g. " [1, 2]".
const marker = fc.array(fc.integer({ min: 1, max: 99 }), { minLength: 1, maxLength: 3 }).map((ns) => `[${ns.join(", ")}]`);
const prose = fc.array(fc.oneof({ weight: 4, arbitrary: word }, { weight: 1, arbitrary: marker }), { minLength: 1, maxLength: 8 })
  .map((ws) => ws.join(" ") + ".");
// Text that may be nothing but a marker once stripped.
const maybeEmpty = fc.oneof(prose, marker, fc.constant(""), fc.constant("  "));

const citedArb = fc.record({ text: maybeEmpty, source_ids: ids });
const row = fc.record({ claim: maybeEmpty, finding: maybeEmpty, status: fc.constantFrom("ok", "warn", "false"), source_ids: ids });
const explainer = fc.record({
  topic_id: fc.constant(1),
  summary: fc.option(fc.array(citedArb, { maxLength: 3 })),
  eli5: fc.option(fc.array(citedArb, { maxLength: 3 })),
  affects: fc.option(maybeEmpty),
  affects_source_ids: ids,
  action: fc.option(fc.constantFrom("try", "read", "skip")),
  action_label: fc.constant("Open"),
  action_url: fc.option(fc.constantFrom("https://github.com/a/b", "ftp://x", "")),
  action_meta: fc.constant(null),
  action_reason: fc.option(maybeEmpty),
  action_source_ids: ids,
  legit_verdict: fc.option(fc.constantFrom("verified", "mixed", "mostly_hype", "too_early", "bogus")),
  legit_confidence: fc.option(fc.constantFrom("low", "medium", "high")),
  legit_rows: fc.option(fc.array(row, { maxLength: 3 })),
  takes: fc.option(fc.array(fc.record({
    side: fc.constantFrom("bull", "bear"), text: fc.oneof(prose, fc.constant("")), author: fc.constant("a"),
    source_id: fc.integer({ min: 1, max: 15 }),
  }), { maxLength: 3 })),
  timeline: fc.option(fc.array(fc.record({ date: fc.constant("2026-12-01"), event: maybeEmpty, source_id: fc.integer({ min: 1, max: 15 }) }), { maxLength: 3 })),
  glossary: fc.option(fc.array(fc.record({ term: fc.constantFrom("LoRA", "MoE"), definition: maybeEmpty, source_ids: ids }), { maxLength: 3 })),
  related_topic_ids: fc.constant(null),
  generated_at: fc.constant("2026-12-01T00:00:00Z"),
});

// A Skip with an uncited reason: the exact shape from the review that let uncited text through.
const UNCITED_SKIP = {
  topic_id: 1, summary: [{ text: "It is a thing.", source_ids: [1] }], eli5: null,
  affects: "Python devs", affects_source_ids: null, action: "skip", action_label: null, action_url: null, action_meta: null,
  action_reason: "Only matters to robotics labs.", action_source_ids: [], legit_verdict: "verified", legit_confidence: "high",
  legit_rows: [{ claim: "Claim [1]", finding: "[2]", status: "ok", source_ids: [1] }],
  takes: [{ side: "bull", text: "", author: "a", source_id: 1 }],
  timeline: [{ date: "2026-12-01", event: "[3]", source_id: 1 }],
  glossary: [{ term: "KV", definition: "A cache." }, { term: "MoE", definition: "Experts [1, 2].", source_ids: [1] }],
  related_topic_ids: null, generated_at: "2026-12-01T00:00:00Z",
};

const run = (prop, examples = []) => fc.assert(prop, { numRuns: 300, examples });

test("uncited_affects_hidden (e142ca9): the affects line is shown only with valid citations", () => {
  run(fc.property(explainer, (ex) => {
    const out = c.normalizeExplainer(ex, num);
    if (out.affects != null) assert.ok(cited(out.affects_source_ids), `uncited affects shown: ${out.affects}`);
  }), [[UNCITED_SKIP]]);
});

test("uncited_glossary_hidden (e142ca9): every glossary term shown is cited", () => {
  run(fc.property(explainer, (ex) => {
    for (const g of c.normalizeExplainer(ex, num).glossary ?? []) assert.ok(cited(g.source_ids), `uncited term shown: ${g.term}`);
  }), [[UNCITED_SKIP]]);
});

test("uncited_skip_reason_hidden (e142ca9): a Skip is shown only with a cited reason", () => {
  run(fc.property(explainer, (ex) => {
    const p = c.presentExplainer(ex, num);
    if (p.action === "skip") {
      assert.ok(p.actionReason, "Skip shown without a reason");
      assert.ok(cited(p.actionReasonIds), "Skip shown with an uncited reason");
    }
  }), [[UNCITED_SKIP]]);
});

test("uncited_claim_summary_hidden (e142ca9): a breakout's claim summary is shown only when cited", () => {
  const breakout = fc.record({
    claim_rows: fc.option(fc.array(row, { maxLength: 3 })),
    verdict: fc.option(fc.constantFrom("checks_out", "overstated", "unverified", "false")),
    claim_summary: fc.option(prose),
    claim_summary_source_ids: ids,
  });
  run(fc.property(breakout, (b) => {
    const p = c.presentClaimCheck(b, num);
    // Before the fix the result had no claimSummary at all and the page showed b.claim_summary raw.
    assert.ok("claimSummary" in p, "claim summary passed through unchecked");
    if (p.claimSummary != null) assert.ok(cited(p.claimSummaryIds));
    else assert.equal(p.claimSummary, null);
  }), [[{ claim_rows: [], verdict: "checks_out", claim_summary: "Bitcoin falls in 21 seconds.", claim_summary_source_ids: null }]]);
});

const LEAK = /(?:^|\s)\[\d{1,2}(?:\s*[,;–-]\s*\d{1,2})*\](?=[\s.,;:!?)]|$)/;

test("inline_citation_markers_stripped (ff1347d): no copied [n] marker reaches the page", () => {
  run(fc.property(explainer, (ex) => {
    const out = c.normalizeExplainer(ex, num);
    const texts = [
      ...(out.summary ?? []).map((s) => s.text), ...(out.eli5 ?? []).map((s) => s.text),
      ...(out.legit_rows ?? []).flatMap((r) => [r.claim, r.finding]), ...(out.glossary ?? []).map((g) => g.definition),
      out.affects, out.action_reason,
    ].filter(Boolean);
    for (const t of texts) assert.ok(!LEAK.test(t), `marker leaked: ${t}`);
  }), [[{ ...UNCITED_SKIP, summary: [{ text: "Fewer steps than Adam [1, 2].", source_ids: [1] }] }]]);
});

test("strip_keeps_indexes_and_years (ac38a98): array indexes and years survive citation stripping", () => {
  const ident = fc.constantFrom("x", "arr", "logits", "h");
  const keep = fc.oneof(
    fc.tuple(ident, fc.integer({ min: 0, max: 99 })).map(([v, i]) => `${v}[${i}]`),         // array index, no space
    fc.integer({ min: 100, max: 2099 }).map((y) => `[${y}]`),                                 // a year or big number
  );
  run(fc.property(fc.array(word, { maxLength: 4 }), keep, fc.array(word, { maxLength: 4 }), (pre, k, post) => {
    const text = [...pre, k, ...post].join(" ");
    assert.ok(c.stripInlineCites(text).includes(k), `"${k}" was stripped from "${text}"`);
  }), [[["see"], "x[0]", ["here"]], [["in"], "[2024]", []]]);
});

test("rows_left_empty_dropped (ac38a98): no shown row or term is blank after stripping markers", () => {
  run(fc.property(explainer, (ex) => {
    const out = c.normalizeExplainer(ex, num);
    for (const r of out.legit_rows ?? []) assert.ok(r.claim.trim() && r.finding.trim(), "blank legit row shown");
    for (const g of out.glossary ?? []) assert.ok(g.definition.trim(), "blank glossary definition shown");
    for (const e of out.timeline ?? []) assert.ok(e.event.trim(), "blank timeline event shown");
  }), [[{ ...UNCITED_SKIP, legit_rows: [{ claim: "Claim", finding: "[2]", status: "ok", source_ids: [1] }] }]]);
});

test("claim_rows_left_empty_dropped (ac38a98): no blank claim row is shown on a breakout", () => {
  run(fc.property(fc.array(row, { maxLength: 4 }), (rows) => {
    for (const r of c.presentClaimCheck({ claim_rows: rows, verdict: "checks_out" }, num).rows)
      assert.ok(r.claim.trim() && r.finding.trim(), "blank claim row shown");
  }), [[[{ claim: "[1]", finding: "Found it.", status: "ok", source_ids: [1] }]]]);
});

test("empty_takes_hidden (9b35f35): every take shown has text and a numbered source", () => {
  run(fc.property(explainer, (ex) => {
    for (const t of c.sourced(ex, num).takes) {
      assert.ok(t.text, "blank take shown");
      assert.ok(num[t.source_id], "take with an unknown source shown");
    }
  }), [[UNCITED_SKIP]]);
});

test("verdict_needs_sourced_row (9b35f35): a verdict other than too_early always rests on a sourced row", () => {
  assert.equal(typeof c.presentExplainer, "function", "no shared verdict rule: Radar showed legit_verdict raw");
  run(fc.property(explainer, (ex) => {
    const p = c.presentExplainer(ex, num);
    if (p.verdict !== "too_early") assert.ok(p.legit.length > 0 && p.legit.every((r) => cited(r.source_ids)));
  }), [[{ ...UNCITED_SKIP, legit_rows: [{ claim: "c", finding: "f", status: "ok", source_ids: [14] }] }]]);
});

test("radar_and_trend_page_agree (9b35f35): the Radar badge/action equal the Trend page's (normalizing is idempotent)", () => {
  assert.equal(typeof c.normalizeExplainer, "function", "Radar and Trend page used different rules");
  run(fc.property(explainer, (ex) => {
    const radar = c.presentExplainer(ex, num);
    const page = c.normalizeExplainer(ex, num);
    assert.equal(page.legit_verdict, radar.verdict);
    assert.equal(page.action, radar.action);
    assert.deepEqual(c.normalizeExplainer(page, num), page);
  }));
});

test("claim_verdict_needs_sourced_row (9b35f35): a breakout without a sourced claim row is unverified", () => {
  assert.equal(typeof c.presentClaimCheck, "function", "rail and Breakout page used different rules");
  run(fc.property(fc.array(row, { maxLength: 3 }), fc.constantFrom("checks_out", "overstated", "false"), (rows, verdict) => {
    const p = c.presentClaimCheck({ claim_rows: rows, verdict }, num);
    if (p.rows.length === 0) assert.equal(p.verdict, "unverified");
  }));
});
