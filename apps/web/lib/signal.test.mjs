import { test } from "node:test";
import assert from "node:assert/strict";
import { bestPair, byStance, dayKey, excerpt, whoIsTalking, markCaughtUp, minutesSaved, moodOf, moodScore, moodShift, overallMood, receiptLines, streak } from "./signal.ts";

const m = (positive, mixed, skeptical, neutral) => ({ positive, mixed, skeptical, neutral });

test("mood score and labels", () => {
  assert.equal(moodScore(m(0.6, 0.2, 0.2, 0)), 40);
  assert.equal(moodScore(m(0, 0, 0, 1)), 0);
  assert.equal(moodOf(m(0.7, 0.1, 0.1, 0.1)).kind, "love");
  assert.equal(moodOf(m(0.3, 0.2, 0.3, 0.2)).kind, "split");
  assert.equal(moodOf(m(0.1, 0.1, 0.6, 0.2)).kind, "skeptical");
  assert.equal(moodOf(m(0.05, 0, 0.05, 0.9)).kind, "quiet");
});

test("mood shift flags flips, not small moves", () => {
  assert.equal(moodShift(null, m(1, 0, 0, 0)), null);
  assert.deepEqual(moodShift(m(0.5, 0.2, 0.3, 0), m(0.55, 0.2, 0.25, 0)), { delta: 10, flipped: false });
  assert.equal(moodShift(m(0.7, 0.1, 0.2, 0), m(0.2, 0.1, 0.7, 0)).flipped, true);
});

test("overall mood is weighted by kept posts", () => {
  const o = overallMood([{ mood: m(1, 0, 0, 0), kept: 3 }, { mood: m(0, 0, 1, 0), kept: 1 }]);
  assert.equal(o.positive, 0.75);
  assert.equal(o.skeptical, 0.25);
  assert.deepEqual(overallMood([]), m(0, 0, 0, 0));
});

test("receipt lines drop zeros and sort biggest first", () => {
  const r = receiptLines({ bait: 3, spam: 0, low_credibility: 9, weird_code: 1 });
  assert.deepEqual(r.map((x) => x.code), ["low_credibility", "bait", "weird_code"]);
  assert.equal(r[0].label, "low-credibility accounts");
  assert.equal(r[2].label, "weird code");
});

test("minutes saved", () => {
  assert.equal(minutesSaved(0), 1);
  assert.equal(minutesSaved(1200), 120);
});

test("best pair prefers credibility, falls back to mixed for the skeptical side", () => {
  const p = (id, stance, credibility, likes = 0) => ({ id, stance, credibility, likes, reposts: 0 });
  const { pos, neg } = bestPair([p(1, "positive", 0.6, 900), p(2, "positive", 0.9), p(3, "mixed", 0.7), p(4, "neutral", 1)]);
  assert.equal(pos.id, 2);
  assert.equal(neg.id, 3);
  assert.deepEqual(bestPair([]), { pos: null, neg: null });
});

test("streak counts back from today or yesterday and forgives one gap a week", () => {
  const D = 86400_000;
  const now = Date.parse("2026-12-12T12:00:00");
  const k = (n) => dayKey(now - n * D);
  assert.equal(streak([k(0), k(1), k(2)], now), 3);
  assert.equal(streak([k(1), k(2)], now), 2);                 // not read yet today: still alive
  assert.equal(streak([k(0), k(2), k(3)], now), 3);           // one gap forgiven
  assert.equal(streak([k(0), k(2), k(4)], now), 2);           // second gap within a week ends it
  assert.equal(streak([], now), 0);
  assert.deepEqual(markCaughtUp([k(1)], now), [k(1), k(0)]);
  assert.deepEqual(markCaughtUp([k(0)], now), [k(0)]);
});

test("streak steps by calendar day across DST", () => {
  // Nine days in a row ending just after the US spring-forward night.
  const end = new Date(2026, 2, 9, 0, 30).getTime();
  const days = [];
  for (let i = 0; i < 9; i++) { const d = new Date(end); d.setDate(d.getDate() - i); days.push(dayKey(d.getTime())); }
  assert.equal(streak(days, end), 9);
  assert.equal(streak([dayKey(new Date(2026, 10, 1, 12).getTime())], new Date(2026, 10, 1, 23, 30).getTime()), 1);
});

test("excerpt highlights the quote and handles odd input", () => {
  const e = excerpt("İİİİ great model, works locally", "works locally");
  assert.equal(e.hit, "works locally");
  const blank = excerpt("x".repeat(300), "   ");
  assert.equal(blank.hit, "");
  assert.equal(blank.before.length, 240);
  assert.equal(excerpt("Fast (really) fast", "(really)").hit, "(really)");
});

test("who is talking and grouping by stance", () => {
  const p = (role, stance) => ({ role, stance });
  const posts = [p("Engineer", "positive"), p(null, null), p("Engineer", "skeptical"), p("Researcher", "positive")];
  assert.deepEqual(whoIsTalking(posts), [{ role: "Engineer", n: 2 }, { role: "Other", n: 1 }, { role: "Researcher", n: 1 }]);
  assert.deepEqual(byStance(posts).map((g) => [g.stance, g.posts.length]), [["positive", 2], ["skeptical", 1], ["neutral", 1]]);
});

test("excerpt drops links so a quoted post's URL never leads the quote", () => {
  // Dec 13 live QA: "The case against" opened with https://x.com/aaronmring/status/2131…?a=Poq_TB…
  const e = excerpt("https://x.com/aaronmring/status/2131614472037134665?a=Poq_TB a researcher from Hutch institute says it is basically unforgivable", "basically unforgivable");
  assert.ok(!(e.before + e.hit + e.after).includes("http"));
  assert.equal(e.hit, "basically unforgivable");
  assert.equal(excerpt("https://example.com/only-a-link", null).before, "https://example.com/only-a-link");
});

test("excerpt keeps the raw text when dropping links would lose the quote", () => {
  assert.equal(excerpt("https://example.com/x", "https://example.com/x").hit, "https://example.com/x");
  assert.equal(excerpt("Read https://example.com/post is great", "example.com/post is great").hit, "example.com/post is great");
  assert.equal(excerpt("see https://t.co/abc这很好", "这很好").hit, "这很好");
  assert.equal(excerpt("Wow (https://example.com/a) truly great", null).before, "Wow truly great");
  assert.ok(!excerpt("https://x.com/a/status/1 hot take here", "a quote the model got wrong").before.includes("http"));
});
