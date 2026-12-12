// Property checks for the web app's invariants (docs/invariants.md, R*, V*, C*).
// No dependency: a seeded PRNG generates cases, so every run checks the same 1,000+ cases per property.
// Run: node --test lib/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { rankTopics, scoreOf } from "./radar.ts";
import { baselineFor, diffSince, followChanges, nextVisit, snapshotOf, SNAPSHOT_MAX, VISIT_GAP_MS, FOLLOW_HEAT_DELTA } from "./visits.ts";
import { normalizeExplainer, numberSources, presentClaimCheck, presentExplainer } from "./citations.ts";

const CASES = 1000;
function rng(seed) {
  let s = seed >>> 0;
  return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 2 ** 32);
}
const pick = (r, xs) => xs[Math.floor(r() * xs.length)];
const int = (r, lo, hi) => lo + Math.floor(r() * (hi - lo + 1));
const H = 3600_000;
const NOW = Date.parse("2026-12-12T12:00:00Z");
const VERDICTS = ["verified", "mixed", "mostly_hype", "too_early"];

function randTopics(r, n) {
  return Array.from({ length: n }, (_, i) => {
    const spark = [];
    for (let t = NOW - 40 * 24 * H; t < NOW; t += int(r, 3, 60) * H) spark.push({ t: new Date(t).toISOString(), h: int(r, 0, 100) });
    return {
      id: i + 1, slug: `t${i + 1}`, name: `T${i + 1}`, one_liner: null, category: "Tools",
      first_seen: new Date(NOW - int(r, 0, 60 * 24) * H).toISOString(),
      heat_score: pick(r, [0, int(r, 0, 100), int(r, 0, 100) + 0.5]), velocity: int(r, -30, 30),
      status: pick(r, ["rising", "peaking", "fading"]), source_count: 2, interest_tags: [], updated_at: "",
      spark, legit: pick(r, VERDICTS), action: null, topTake: null, glossaryTerms: [],
    };
  });
}

test("R1-R3: ranks are 1..N, must-knows first, then by score, unscored-and-cold dropped, NEW iff < 24h old", () => {
  const r = rng(1);
  for (let c = 0; c < CASES; c++) {
    const topics = randTopics(r, int(r, 0, 25)).map((t) => ({
      ...t, importance: pick(r, [0, int(r, 0, 100)]), must_know: r() < 0.15, importance_parts: null,
    }));
    const out = rankTopics(topics, [], NOW);
    assert.deepEqual(out.map((t) => t.rank), out.map((_, i) => i + 1));
    assert.equal(out.length, topics.filter((t) => t.importance > 0 || t.heat_score > 0).length);
    const firstPlain = out.findIndex((t) => !t.must_know);
    if (firstPlain >= 0) assert.ok(out.slice(firstPlain).every((t) => !t.must_know));
    for (let i = 1; i < out.length; i++) {
      if (out[i].must_know === out[i - 1].must_know) assert.ok(scoreOf(out[i - 1]) >= scoreOf(out[i]));
    }
    for (const t of out) assert.equal(t.isNew, NOW - Date.parse(t.first_seen) < 24 * H);
  }
});

test("V1-V2: the baseline stays fixed for a whole visit, and a new visit compares with the last view", () => {
  const r = rng(2);
  for (let c = 0; c < CASES; c++) {
    let state = null, now = NOW, visitBase, lastView = null;
    for (let v = 0; v < int(r, 1, 12); v++) {
      const gap = pick(r, [int(r, 1, 59) * 60_000, VISIT_GAP_MS, VISIT_GAP_MS + 1, int(r, 2, 72) * H]);
      now += gap;
      const entries = randTopics(r, int(r, 1, 6)).map((t, i) => ({ slug: t.slug, heat_score: t.heat_score, legit: t.legit, rank: i + 1 }));
      const base = baselineFor(state, now);
      if (state && gap > VISIT_GAP_MS) {
        assert.deepEqual(base, { at: lastView.at, topics: lastView.topics });   // V2
        visitBase = base;
      } else if (state) {
        assert.deepEqual(base, visitBase);                                      // V1
      } else {
        assert.equal(base, null);
        visitBase = null;
      }
      state = nextVisit(state, entries, now);
      assert.deepEqual(state.baseline, base);
      lastView = { at: now, topics: snapshotOf(entries) };
    }
  }
});

// Counterexample before the fix: the snapshot kept only the first 200 topics, so with 260 on the radar
// a reshuffle called 60 old topics "new".
test("V3: a topic is called new only if it was not on the radar at the baseline", () => {
  const r = rng(3);
  for (let c = 0; c < 60; c++) {
    const n = pick(r, [5, 199, 200, 201, 260, SNAPSHOT_MAX - 1, SNAPSHOT_MAX, SNAPSHOT_MAX + 60]);
    const before = Array.from({ length: n }, (_, i) => ({ slug: `t${i}`, heat_score: 50, legit: "too_early", rank: i + 1 }));
    const base = baselineFor(nextVisit(null, before, NOW - 2 * H), NOW);
    const now = [...before].reverse().map((t, i) => ({ ...t, rank: i + 1 }));   // same topics, order flipped
    assert.equal(diffSince(base, now).newCount, 0, `n=${n}`);
    // and a genuinely new topic is still reported whenever the snapshot holds every topic (even exactly
    // SNAPSHOT_MAX); only past the cap is "new" unknowable, so it is not claimed.
    const added = [{ slug: "fresh", heat_score: 99, legit: "too_early", rank: 1 }, ...now];
    assert.equal(diffSince(base, added).newCount, n <= SNAPSHOT_MAX ? 1 : 0, `n=${n}`);
  }
});

test("F1: a followed topic is flagged iff heat moved by more than the threshold or its verdict changed", () => {
  const r = rng(4);
  for (let c = 0; c < CASES; c++) {
    const topics = randTopics(r, 5).map((t) => ({ slug: t.slug, heat_score: t.heat_score, legit: t.legit }));
    const seen = Object.fromEntries(topics.map((t) => [t.slug, { heat: int(r, 0, 100), legit: pick(r, VERDICTS), at: 0 }]));
    const out = followChanges(topics.map((t) => t.slug), seen, topics);
    for (const t of topics) {
      const moved = Math.abs(Math.round(t.heat_score) - seen[t.slug].heat) > FOLLOW_HEAT_DELTA;
      assert.equal(!!out[t.slug], moved || seen[t.slug].legit !== t.legit);
    }
  }
});

function randExplainer(r, ids) {
  // mostly valid ids, so the cited branches (verdicts, Try/Read/Skip) get exercised too
  const anyIds = () => Array.from({ length: int(r, 0, 3) }, () => (r() < 0.85 && ids.length ? pick(r, ids) : pick(r, [999, 1000])));
  const maybe = (x) => (r() < 0.15 ? null : x);
  const text = () => pick(r, ["A fact.", "A fact.", "Another.", "Shown [1].", " [2]", "", "  ", "Two [1, 2] here."]);
  return {
    topic_id: 1,
    summary: maybe(Array.from({ length: int(r, 0, 3) }, () => ({ text: text(), source_ids: anyIds() }))),
    eli5: maybe(Array.from({ length: int(r, 0, 2) }, () => ({ text: text(), source_ids: anyIds() }))),
    affects: maybe(text()), affects_source_ids: maybe(anyIds()),
    action: pick(r, ["try", "read", "skip", null, "bogus"]), action_label: "x",
    action_url: pick(r, ["https://a.b/c", "https://x.y/z", "http://p.q", "javascript:alert(1)", null, ""]), action_meta: null,
    action_reason: maybe(text()), action_source_ids: maybe(anyIds()),
    legit_verdict: pick(r, [...VERDICTS, null, "bogus"]), legit_confidence: pick(r, ["low", "high", null]),
    legit_rows: maybe(Array.from({ length: int(r, 0, 3) }, () => ({ claim: text(), finding: text(), status: "ok", source_ids: anyIds() }))),
    takes: maybe(Array.from({ length: int(r, 0, 3) }, () => ({ side: pick(r, ["bull", "bear"]), text: text(), author: "a", source_id: pick(r, [...ids, 999]) }))),
    timeline: maybe(Array.from({ length: int(r, 0, 2) }, () => ({ date: "2026-12-01", event: text(), source_id: pick(r, [...ids, 999]) }))),
    glossary: maybe(Array.from({ length: int(r, 0, 2) }, () => ({ term: pick(r, ["LoRA", ""]), definition: text(), source_ids: anyIds() }))),
    related_topic_ids: null, generated_at: "",
  };
}

test("C1-C4: everything shown cites numbered sources, verdicts and actions need support, and cleaning is idempotent", () => {
  const r = rng(5);
  const hit = { verdict: 0, tryRead: 0, skip: 0 };
  for (let c = 0; c < 5 * CASES; c++) {
    const sources = Array.from({ length: int(r, 0, 5) }, (_, i) => ({ id: i + 1, kind: pick(r, ["origin", "primary", "discussion", "post", "x_post", "bogus"]) }));
    const { num } = numberSources(sources);
    const ex = r() < 0.05 ? null : randExplainer(r, sources.map((s) => s.id));
    const p = presentExplainer(ex, num);
    const cited = (ids) => Array.isArray(ids) && ids.length > 0 && ids.every((id) => num[id]);
    for (const s of [...p.summary, ...p.eli5]) assert.ok(s.text && cited(s.source_ids));
    for (const row of p.legit) assert.ok(row.claim && row.finding && cited(row.source_ids));
    for (const t of p.takes) assert.ok(num[t.source_id]);
    for (const e of p.timeline) assert.ok(e.event && num[e.source_id]);
    for (const g of p.glossary) assert.ok(g.definition && cited(g.source_ids));
    if (p.affects) assert.ok(cited(p.affectsIds));
    if (p.actionReason) assert.ok(cited(p.actionReasonIds));
    if (p.verdict !== "too_early") { assert.ok(p.legit.length > 0); hit.verdict++; }
    if (p.action === "try" || p.action === "read") hit.tryRead++;
    if (p.action === "skip") hit.skip++;
    if (p.action) assert.ok(p.summary.length > 0);
    if (p.action === "try" || p.action === "read") assert.match(ex.action_url, /^https?:\/\//);
    if (p.action === "skip") assert.ok(p.actionReason);
    const once = normalizeExplainer(ex, num);
    assert.deepEqual(normalizeExplainer(once, num), once);
    if (once) assert.equal(presentExplainer(once, num).verdict, p.verdict);
  }
  // not vacuous: each guarded branch is reached many times
  assert.ok(hit.verdict > 100 && hit.tryRead > 100 && hit.skip > 25, JSON.stringify(hit));
});

test("C5: a claim check shows a verdict other than unverified only with a cited row", () => {
  const r = rng(6);
  for (let c = 0; c < CASES; c++) {
    const ids = Array.from({ length: int(r, 0, 4) }, (_, i) => i + 1);
    const num = Object.fromEntries(ids.map((id, i) => [id, i + 1]));
    const ex = randExplainer(r, ids);
    const out = presentClaimCheck({
      claim_rows: ex.legit_rows, verdict: pick(r, ["checks_out", "overstated", "unverified", "false", null, "x"]),
      claim_summary: ex.affects, claim_summary_source_ids: ex.affects_source_ids,
    }, num);
    if (out.verdict !== "unverified") assert.ok(out.rows.length > 0);
    for (const row of out.rows) assert.ok(row.source_ids.length && row.source_ids.every((id) => num[id]));
    if (out.claimSummary) assert.ok(out.claimSummaryIds.every((id) => num[id]) && out.claimSummaryIds.length);
  }
});
