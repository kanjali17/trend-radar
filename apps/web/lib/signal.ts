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
  const d = new Date(now);
  const back = () => d.setDate(d.getDate() - 1);   // calendar days, so DST changes never skip a date
  const key = () => dayKey(d.getTime());
  if (!set.has(key())) back();
  let n = 0;
  let graceUsedAt = -Infinity;
  for (let i = 0; i < 400; i++, back()) {
    if (set.has(key())) { n++; continue; }
    const prev = new Date(d); prev.setDate(prev.getDate() - 1);
    if (n > 0 && i - graceUsedAt >= 7 && set.has(dayKey(prev.getTime()))) { graceUsedAt = i; continue; }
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

/** Show the post around the quote that backs its stance, with the quote highlighted. */
export function excerpt(text: string, quote: string | null, max = 240): { before: string; hit: string; after: string } {
  // Links read as noise in a quote ("https://x.com/…/status/…?s=…" opened a quoted post), so drop them;
  // the post is one click away. Keep the raw text when dropping them would lose the post or the quote.
  const flat = (s: string) => s.replace(/\s+/g, " ").trim();
  const words = (s: string) => flat(s.replace(/https?:\/\/[^\s()<>"\u0080-\uffff]+/g, " ").replace(/\(\s*\)|\[\s*\]/g, " "));
  const [t, wq] = [words(text), words(quote ?? "")];
  const has = (hay: string, needle: string) => !!needle && hay.toLowerCase().includes(needle.toLowerCase());
  // Fall back to the raw text only when the quote is found there but not in the link-free text.
  const keep = !!t && (has(t, wq) || !has(flat(text), flat(quote ?? "")));
  const clean = keep ? t : flat(text);
  const q = keep ? wq : flat(quote ?? "");
  const cut = () => ({ before: clean.length > max ? clean.slice(0, max - 1) + "…" : clean, hit: "", after: "" });
  if (!q) return cut();
  // Case-insensitive search on the original string, so positions line up with what is shown.
  const m = new RegExp(q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "i").exec(clean);
  if (!m) return cut();
  const at = m.index;
  const len = m[0].length;
  const room = Math.max(0, max - len);
  const start = Math.max(0, at - Math.floor(room / 2));
  const end = Math.min(clean.length, at + len + Math.ceil(room / 2));
  return {
    before: (start > 0 ? "…" : "") + clean.slice(start, at),
    hit: clean.slice(at, at + len),
    after: clean.slice(at + len, end) + (end < clean.length ? "…" : ""),
  };
}

/** Who is talking: kept voices by role, biggest first ("Other" for no role). */
export function whoIsTalking(posts: SignalPost[]): { role: string; n: number }[] {
  const m = new Map<string, number>();
  for (const p of posts) m.set(p.role ?? "Other", (m.get(p.role ?? "Other") ?? 0) + 1);
  return [...m].map(([role, n]) => ({ role, n })).sort((a, b) => b.n - a.n || a.role.localeCompare(b.role));
}

export const STANCE_ORDER: Stance[] = ["positive", "skeptical", "mixed", "neutral"];

/** Posts grouped by stance in display order; unlabelled posts go with neutral. */
export function byStance(posts: SignalPost[]): { stance: Stance; posts: SignalPost[] }[] {
  return STANCE_ORDER.map((stance) => ({
    stance, posts: posts.filter((p) => (p.stance ?? "neutral") === stance),
  })).filter((g) => g.posts.length > 0);
}
