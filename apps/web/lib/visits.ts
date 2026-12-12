// Pure helpers for "Since your last visit" and follow change badges (no React, no storage).
// Type-only imports: the unit tests load this module directly with Node's type stripping.
import type { Verdict } from "./types";

/** What we remember about a topic: its heat, verdict and (for the radar) its rank. */
export interface TopicMark {
  heat: number;
  legit: Verdict;
  rank?: number | null;
}
export type RadarSnapshot = Record<string, TopicMark>;

/** A past moment to compare against: when it was and what the radar looked like then. */
export interface Baseline {
  at: number;
  topics: RadarSnapshot;
  /** The radar had more topics than SNAPSHOT_MAX, so some were left out of `topics`. */
  truncated?: boolean;
}

/**
 * Stored in localStorage. `seenAt`/`topics` are the latest radar view. `baseline` is the radar as
 * it was at the end of the previous visit; it stays for the whole visit until dismissed.
 */
export interface VisitState {
  seenAt: number;
  topics: RadarSnapshot;
  truncated?: boolean;
  baseline: Baseline | null;
}

/** A new visit starts when the radar hasn't been opened for this long. */
export const VISIT_GAP_MS = 3600_000;
/** Followed topics get a badge when heat moved by more than this since the user last looked. */
export const FOLLOW_HEAT_DELTA = 15;
/** Cap the snapshot so localStorage stays small (about 90 bytes a topic, twice: latest view and baseline). */
export const SNAPSHOT_MAX = 1000;

export interface RadarEntry {
  slug: string;
  heat_score: number;
  legit: Verdict;
  rank?: number | null;
}

export function snapshotOf(topics: RadarEntry[]): RadarSnapshot {
  const out: RadarSnapshot = {};
  for (const t of topics.slice(0, SNAPSHOT_MAX)) out[t.slug] = { heat: Math.round(t.heat_score), legit: t.legit, rank: t.rank ?? null };
  return out;
}

const isObject = (v: unknown): boolean => !!v && typeof v === "object" && !Array.isArray(v);

/** The baseline to compare with right now, or null (first visit, or dismissed in this visit). */
export function baselineFor(state: VisitState | null, now: number): Baseline | null {
  if (!state || !Number.isFinite(state.seenAt)) return null;
  if (now - state.seenAt > VISIT_GAP_MS) {
    const topics = isObject(state.topics) ? state.topics : {};
    return state.truncated === true ? { at: state.seenAt, topics, truncated: true } : { at: state.seenAt, topics };
  }
  const b = state.baseline;
  return b && Number.isFinite(b.at) && isObject(b.topics) ? b : null;
}

/** State to store after viewing the radar now. Keeps the same baseline baselineFor returned. */
export function nextVisit(state: VisitState | null, topics: RadarEntry[], now: number): VisitState {
  const next: VisitState = { seenAt: now, topics: snapshotOf(topics), baseline: baselineFor(state, now) };
  if (topics.length > SNAPSHOT_MAX) next.truncated = true;
  return next;
}

export type Change = { kind: "new" } | { kind: "up"; n: number } | { kind: "verdict"; from: Verdict; to: Verdict };

export interface VisitDiff {
  since: number;
  newCount: number;
  upCount: number;
  verdictCount: number;
  /** Per slug, what changed (a topic can be both moved up and verdict changed). */
  changes: Record<string, Change[]>;
}

/**
 * Compare the current radar with a baseline. Topics without a rank only count for verdicts. A topic
 * missing from a truncated snapshot may just have been past the cap, so it is not called new.
 */
export function diffSince(base: Baseline, topics: RadarEntry[]): VisitDiff {
  const full = base.truncated === true;
  const changes: Record<string, Change[]> = {};
  let newCount = 0, upCount = 0, verdictCount = 0;
  const add = (slug: string, c: Change) => (changes[slug] ??= []).push(c);
  for (const t of topics) {
    const was = base.topics[t.slug];
    if (!was) {
      if (t.rank != null && !full) { add(t.slug, { kind: "new" }); newCount++; }
      continue;
    }
    if (t.rank != null && was.rank != null && t.rank < was.rank) { add(t.slug, { kind: "up", n: was.rank - t.rank }); upCount++; }
    if (was.legit && was.legit !== t.legit) { add(t.slug, { kind: "verdict", from: was.legit, to: t.legit }); verdictCount++; }
  }
  return { since: base.at, newCount, upCount, verdictCount, changes };
}

export function hasChanges(d: VisitDiff | null): d is VisitDiff {
  return !!d && d.newCount + d.upCount + d.verdictCount > 0;
}

/** "4 new, 2 moved up, 1 verdict changed" (parts with 0 left out). */
export function diffSummary(d: VisitDiff): string {
  const parts: string[] = [];
  if (d.newCount) parts.push(`${d.newCount} new`);
  if (d.upCount) parts.push(`${d.upCount} moved up`);
  if (d.verdictCount) parts.push(`${d.verdictCount} ${d.verdictCount === 1 ? "verdict" : "verdicts"} changed`);
  return parts.join(", ");
}

/** "Tue 4 PM" within the last week, "Dec 2" before that. */
export function sinceLabel(at: number, now: number, timeZone?: string): string {
  const d = new Date(at);
  if (now - at < 6 * 86400_000) {
    const day = d.toLocaleDateString("en-US", { weekday: "short", timeZone });
    const hour = d.toLocaleTimeString("en-US", { hour: "numeric", timeZone });
    return `${day} ${hour}`;
  }
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone });
}

/** What the user saw when they last looked at each followed topic. */
export type SeenMap = Record<string, { heat: number; legit: Verdict; at: number }>;

export interface FollowChange {
  heatDelta: number;
  verdict: { from: Verdict; to: Verdict } | null;
}

/** Followed topics whose heat moved more than FOLLOW_HEAT_DELTA, or whose verdict changed. */
export function followChanges(follows: string[], seen: SeenMap, topics: RadarEntry[]): Record<string, FollowChange> {
  const out: Record<string, FollowChange> = {};
  if (!isObject(seen)) return out;
  const bySlug = new Map(topics.map((t) => [t.slug, t]));
  for (const slug of follows) {
    const t = bySlug.get(slug);
    const was = seen[slug];
    if (!t || !was) continue;
    const heatDelta = Math.round(t.heat_score) - was.heat;
    const verdict = was.legit && was.legit !== t.legit ? { from: was.legit, to: t.legit } : null;
    if (Math.abs(heatDelta) > FOLLOW_HEAT_DELTA || verdict) out[slug] = { heatDelta, verdict };
  }
  return out;
}

/** Short badge text: "More important now", "Quieter now", "Verdict changed", or a mix. */
export function followBadge(c: FollowChange): string {
  const parts: string[] = [];
  if (Math.abs(c.heatDelta) > FOLLOW_HEAT_DELTA) parts.push(c.heatDelta > 0 ? "More important now" : "Quieter now");
  if (c.verdict) parts.push("Verdict changed");
  return parts.join(" · ");
}

/**
 * Give followed topics without a "seen" entry one now (followed before this feature existed),
 * so they start without a badge. Returns null when nothing needs adding.
 */
export function seedSeen(follows: string[], seen: SeenMap, topics: RadarEntry[], now: number): SeenMap | null {
  const bySlug = new Map(topics.map((t) => [t.slug, t]));
  let next: SeenMap | null = null;
  for (const slug of follows) {
    const t = bySlug.get(slug);
    if (!t || seen[slug]) continue;
    next ??= { ...seen };
    next[slug] = { heat: Math.round(t.heat_score), legit: t.legit, at: now };
  }
  return next;
}
