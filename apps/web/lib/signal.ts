/** The Signal: pure helpers for mood, shifts, the filter receipt and the caught-up streak. */

export type Stance = "positive" | "mixed" | "skeptical" | "neutral";
export interface Mood { positive: number; mixed: number; skeptical: number; neutral: number }

export interface SignalPost {
  id: number;
  topic_id: number;
  source: "x" | "hn" | "bsky";
  url: string;
  text: string;
  author_handle: string;
  author_name: string | null;
  role: string | null;
  tier: "known" | "practitioner" | "established" | null;
  credibility: number;
  sourced: boolean;
  reasons: string[];
  stance: Stance | null;
  stance_quote: string | null;
  likes: number | null;
  reposts: number | null;
  posted_at: string | null;
}

export interface MoodRow extends Mood {
  topic_id: number;
  day: string;
  kept: number;
  seen: number;
  receipt: Record<string, number>;
}

export interface SignalRun { ran_at: string; seen: number; kept: number; receipt: Record<string, number>; sources: Record<string, number> }

export const REJECT_LABELS: Record<string, string> = {
  bait: "engagement bait",
  low_credibility: "low-credibility accounts",
  off_topic: "off topic",
  spam: "spam and promo links",
  hype_only: "hype with nothing behind it",
  too_short: "one-line reactions",
  duplicate: "copies of the same post",
  new_account: "brand-new accounts",
  promo: "stock and coin pumping",
};

/** -100..100: positive minus skeptical, over posts that hold an opinion. */
export function moodScore(m: Mood): number {
  const opinion = m.positive + m.mixed + m.skeptical;
  if (opinion <= 0) return 0;
  return Math.round((100 * (m.positive - m.skeptical)) / opinion);
}

export type MoodKind = "love" | "positive" | "split" | "skeptical" | "quiet";

export function moodOf(m: Mood): { kind: MoodKind; label: string } {
  const opinion = m.positive + m.mixed + m.skeptical;
  if (opinion < 0.2) return { kind: "quiet", label: "Mostly news, few opinions" };
  const s = moodScore(m);
  if (s >= 50) return { kind: "love", label: "Builders are into it" };
  if (s >= 15) return { kind: "positive", label: "Leaning positive" };
  if (s <= -40) return { kind: "skeptical", label: "Builders are skeptical" };
  if (s <= -15) return { kind: "skeptical", label: "Leaning skeptical" };
  return { kind: "split", label: "Split opinions" };
}

/** Mood change since the previous day with data. A flip is a 30+ point swing or a change of side. */
export function moodShift(prev: Mood | null, cur: Mood): { delta: number; flipped: boolean } | null {
  if (!prev) return null;
  const a = moodScore(prev);
  const b = moodScore(cur);
  const delta = b - a;
  const flipped = Math.abs(delta) >= 30 || (Math.sign(a) !== Math.sign(b) && Math.abs(a) >= 15 && Math.abs(b) >= 15);
  return { delta, flipped };
}

/** Mood across trends, weighted by how many credible posts each trend has. */
export function overallMood(rows: { mood: Mood; kept: number }[]): Mood {
  const total = rows.reduce((n, r) => n + r.kept, 0);
  const out: Mood = { positive: 0, mixed: 0, skeptical: 0, neutral: 0 };
  if (!total) return out;
  for (const r of rows) {
    for (const k of Object.keys(out) as (keyof Mood)[]) out[k] += (r.mood[k] * r.kept) / total;
  }
  return out;
}

/** Receipt lines, biggest first, zero rows left out. */
export function receiptLines(receipt: Record<string, number>): { code: string; label: string; n: number }[] {
  return Object.entries(receipt)
    .filter(([, n]) => n > 0)
    .map(([code, n]) => ({ code, label: REJECT_LABELS[code] ?? code.replace(/_/g, " "), n }))
    .sort((a, b) => b.n - a.n);
}

/** Minutes of scrolling saved: about 6 seconds per post read for you. */
export function minutesSaved(seen: number): number {
  return Math.max(1, Math.round((seen * 6) / 60));
}

/** Best post per side: the most credible, then the most engaged. */
export function bestPair(posts: SignalPost[]): { pos: SignalPost | null; neg: SignalPost | null } {
  const pick = (want: Stance[]) =>
    posts.filter((p) => p.stance && want.includes(p.stance))
      .sort((a, b) => b.credibility - a.credibility || ((b.likes ?? 0) + (b.reposts ?? 0)) - ((a.likes ?? 0) + (a.reposts ?? 0)))[0] ?? null;
  const pos = pick(["positive"]);
  const neg = pick(["skeptical"]) ?? pick(["mixed"]);
  return { pos, neg };
}

/** Local calendar day as YYYY-MM-DD. */
export function dayKey(ms: number): string {
  const d = new Date(ms);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/**
 * Days in a row the reader got caught up, counting back from today (or yesterday, so the streak
 * isn't "lost" before they've had a chance to read today). One missed day is forgiven per week.
 */
export function streak(days: string[], now: number): number {
  const set = new Set(days);
  const DAY = 86400_000;
  let t = now;
  if (!set.has(dayKey(t))) t -= DAY;
  let n = 0;
  let graceUsedAt = -Infinity;
  for (let i = 0; i < 400; i++, t -= DAY) {
    if (set.has(dayKey(t))) { n++; continue; }
    if (n > 0 && i - graceUsedAt >= 7 && set.has(dayKey(t - DAY))) { graceUsedAt = i; continue; }
    break;
  }
  return n;
}

/** Record today as caught up; keeps the last 60 days. */
export function markCaughtUp(days: string[], now: number): string[] {
  const today = dayKey(now);
  if (days.includes(today)) return days;
  return [...days, today].sort().slice(-60);
}
