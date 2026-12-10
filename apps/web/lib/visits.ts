// Type-only imports: the unit tests load this module directly with Node's type stripping.
import type { Verdict } from "./types";

/** What the radar looked like on a visit, per topic slug. Stored in localStorage (no accounts). */
export interface VisitSnapshot {
  at: string;
  topics: Record<string, { rank: number; heat: number; legit: Verdict }>;
}

export interface VisitState {
  prev: VisitSnapshot | null;   // the visit we compare against
  cur: VisitSnapshot | null;    // this visit (kept up to date while it lasts)
}

/** Visits closer together than this count as one visit, so the "since" strip survives reloads. */
export const SESSION_MS = 30 * 60_000;
/** A followed trend gets a badge when its heat moved at least this much. */
export const HEAT_MOVE = 15;

type Topicish = { slug: string; rank: number; heat_score: number; legit: Verdict };

export function snapshotOf(topics: Topicish[], now: number): VisitSnapshot {
  const out: VisitSnapshot["topics"] = {};
  for (const t of topics) out[t.slug] = { rank: t.rank, heat: Math.round(t.heat_score), legit: t.legit };
  return { at: new Date(now).toISOString(), topics: out };
}

/** Roll the stored state forward: a new visit starts when the last one is older than SESSION_MS. */
export function rollVisit(stored: VisitState | null, snap: VisitSnapshot, now: number): VisitState {
  const cur = stored?.cur ?? null;
  if (!cur) return { prev: null, cur: snap };
  const fresh = now - new Date(cur.at).getTime() < SESSION_MS;
  return fresh ? { prev: stored?.prev ?? null, cur: { ...snap, at: cur.at } } : { prev: cur, cur: snap };
}

export interface Change {
  isNew: boolean;
  up: number;                    // ranks gained (0 if none)
  verdictFrom: Verdict | null;   // set when the verdict changed
  heatDelta: number;
}

export function changeOf(prev: VisitSnapshot | null, t: Topicish): Change | null {
  if (!prev) return null;
  const p = prev.topics[t.slug];
  if (!p) return { isNew: true, up: 0, verdictFrom: null, heatDelta: Math.round(t.heat_score) };
  return {
    isNew: false,
    up: Math.max(0, p.rank - t.rank),
    verdictFrom: p.legit !== t.legit ? p.legit : null,
    heatDelta: Math.round(t.heat_score) - p.heat,
  };
}

export const changed = (c: Change | null) => !!c && (c.isNew || c.up > 0 || c.verdictFrom !== null);

/** For a followed trend: worth a badge when heat moved >= HEAT_MOVE or the verdict changed. */
export function followBadge(c: Change | null): string | null {
  if (!c || c.isNew) return null;
  if (c.verdictFrom) return "Verdict changed";
  if (Math.abs(c.heatDelta) >= HEAT_MOVE) return `Heat ${c.heatDelta > 0 ? "▲" : "▼"}${Math.abs(c.heatDelta)}`;
  return null;
}

export interface Summary { added: number; movedUp: number; verdicts: number; since: string }

export function summarize(prev: VisitSnapshot | null, topics: Topicish[]): Summary | null {
  if (!prev) return null;
  let added = 0, movedUp = 0, verdicts = 0;
  for (const t of topics) {
    const c = changeOf(prev, t)!;
    if (c.isNew) added++;
    else {
      if (c.up > 0) movedUp++;
      if (c.verdictFrom) verdicts++;
    }
  }
  return { added, movedUp, verdicts, since: prev.at };
}

/** Rising (fastest climb) vs Top (highest heat). */
export type SortMode = "top" | "rising";
export function sortTopics<T extends { rise: number; heat_score: number; rank: number }>(xs: T[], mode: SortMode): T[] {
  if (mode === "top") return xs;
  return [...xs].sort((a, b) => b.rise - a.rise || b.heat_score - a.heat_score || a.rank - b.rank);
}
