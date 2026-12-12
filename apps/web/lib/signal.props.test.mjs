// Bug-regression properties for the Signal page helpers. Each test fails on the code before its fix (fa675dc).
// Run: node --test lib/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import fc from "fast-check";
import * as s from "./signal.ts";

test("streak_survives_dst (fa675dc): N caught-up days in a row count as N, even across a DST change", () => {
  const tz = process.env.TZ;
  process.env.TZ = "America/New_York";       // Node re-reads TZ, so local days now have 23 and 25 hours
  try {
    // "now" within a week after the 2026 spring-forward (Mar 8) or fall-back (Nov 1), at any minute of the day.
    const nowArb = fc.tuple(fc.constantFrom("2026-03-08", "2026-11-01"), fc.integer({ min: 0, max: 7 }), fc.integer({ min: 0, max: 24 * 60 - 1 }))
      .map(([day, plus, min]) => {
        const d = new Date(`${day}T00:00:00`);
        d.setDate(d.getDate() + plus);
        d.setMinutes(min);
        return d.getTime();
      });
    fc.assert(fc.property(nowArb, fc.integer({ min: 1, max: 20 }), (now, n) => {
      const d = new Date(now);
      const days = [];
      for (let i = 0; i < n; i++) { days.push(s.dayKey(d.getTime())); d.setDate(d.getDate() - 1); }
      assert.equal(s.streak(days, now), n, `streak of ${n} days ending ${days[0]} at ${new Date(now).toString()}`);
    }), { examples: [[new Date("2026-03-09T00:30:00").getTime(), 3]] });
  } finally {
    if (tz === undefined) delete process.env.TZ; else process.env.TZ = tz;
  }
});

const words = fc.array(fc.constantFrom("This", "model", "is", "fast", "GPU", "İstanbul", "Straße", "really", "ok", "\n", "  "), { minLength: 1, maxLength: 30 })
  .map((ws) => ws.join(" "));

test("quote_highlight_matches_quote (fa675dc): the highlighted text is the quote, case aside, even after case-changing characters", () => {
  assert.equal(typeof s.excerpt, "function", "excerpt lived in VoiceQuote.tsx");
  fc.assert(fc.property(words, fc.nat(), fc.nat(), (text, a, b) => {
    const clean = text.replace(/\s+/g, " ").trim();
    const i = Math.min(a, b) % (clean.length + 1), j = Math.max(a, b) % (clean.length + 1);
    const quote = clean.slice(Math.min(i, j), Math.max(i, j)).trim();
    const out = s.excerpt(text, quote);
    if (quote) assert.equal(out.hit.toLowerCase(), quote.toLowerCase(), `quote "${quote}" highlighted as "${out.hit}"`);
  }), { examples: [["İstanbul GPU is fast", 9, 12]] });
});

test("whitespace_quote_no_highlight (fa675dc): a blank quote shows the post as if there were no quote", () => {
  assert.equal(typeof s.excerpt, "function", "excerpt lived in VoiceQuote.tsx");
  fc.assert(fc.property(words, fc.constantFrom(" ", "  ", "\n", "\t "), (text, blank) => {
    assert.deepEqual(s.excerpt(text, blank), s.excerpt(text, null));
  }), { examples: [["word ".repeat(80), " "]] });
});
