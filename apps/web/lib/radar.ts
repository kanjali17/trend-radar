// Type-only imports: the unit tests load this module directly with Node's type stripping.
import type { Range, TopicCard } from "./types";

export const RANGE_MS: Record<Range, number> = { "24h": 86400_000, "7d": 7 * 86400_000, "30d": 30 * 86400_000 };
export const DEFAULT_RANGE: Range = "7d";
/** A topic is NEW for this long after first_seen, whatever range is selected. */
export const NEW_MS = 86400_000;

/** Validate the `range` search param; anything unknown falls back to the default. */
export function parseRange(v: string | null | undefined): Range {
  return v != null && Object.prototype.hasOwnProperty.call(RANGE_MS, v) ? (v as Range) : DEFAULT_RANGE;
}

/** Heat at (or just before) a moment, from a topic's snapshots (sorted by time). */
export function heatAt(t: Pick<TopicCard, "spark">, at: number): number | null {
  let best: number | null = null;
  for (const s of t.spark) {
    if (new Date(s.t).getTime() <= at) best = s.h;
    else break;
  }
  return best;
}

export type Movement = { kind: "new" } | { kind: "up" | "down" | "same"; n: number };

/** ▲n / ▼n / – from previous and current rank; NEW only for topics first seen in the last 24h. */
export function movementOf(firstSeen: string, prevRank: number | undefined, rank: number, now: number): Movement {
  const seen = new Date(firstSeen).getTime();
  if (Number.isFinite(seen) && now - seen < NEW_MS) return { kind: "new" };
  if (prevRank == null || prevRank === rank) return { kind: "same", n: 0 };
  return prevRank > rank ? { kind: "up", n: prevRank - rank } : { kind: "down", n: rank - prevRank };
}

export interface RankedTopic extends TopicCard {
  rank: number;
  movement: Movement;
  rise: number;
  window: number[];
  affects: boolean;
}

/**
 * Rank the radar list. Heat-0 topics are dropped. Non-fading topics take ranks 1..N (the list
 * shows them in that order) and fading ones continue from N+1, so ranks are contiguous in each
 * section. Movement compares with the ranking by heat at the start of the selected range.
 */
export function rankTopics(topics: TopicCard[], range: Range, interests: string[], now: number): RankedTopic[] {
  const start = now - (RANGE_MS[range] ?? RANGE_MS[DEFAULT_RANGE]);
  const live = topics.filter((t) => t.heat_score > 0);
  const byHeat = (a: TopicCard, b: TopicCard) => b.heat_score - a.heat_score;
  const sorted = [
    ...live.filter((t) => t.status !== "fading").sort(byHeat),
    ...live.filter((t) => t.status === "fading").sort(byHeat),
  ];
  const prevHeat = new Map(live.map((t) => [t.id, heatAt(t, start)]));
  const prevRank = new Map(
    live.filter((t) => prevHeat.get(t.id) != null)
      .sort((a, b) => prevHeat.get(b.id)! - prevHeat.get(a.id)!)
      .map((t, i) => [t.id, i + 1]),
  );
  return sorted.map((t, i) => {
    const rank = i + 1;
    const window = t.spark.filter((s) => new Date(s.t).getTime() >= start).map((s) => s.h);
    const movement = movementOf(t.first_seen, prevRank.get(t.id), rank, now);
    // Without a snapshot at the range start: a new topic rose from 0, an older one from its first point in range.
    const before = prevHeat.get(t.id) ?? (movement.kind === "new" ? 0 : window[0] ?? 0);
    return {
      ...t,
      rank,
      movement,
      rise: t.heat_score - before,
      window: window.length ? window : [t.heat_score],
      affects: t.interest_tags.some((tag) => interests.includes(tag)),
    };
  });
}

export function matchesQuery(t: TopicCard, q: string): boolean {
  if (!q) return true;
  const hay = [t.name, t.one_liner, t.category, ...t.glossaryTerms, t.topTake?.author, ...t.interest_tags]
    .filter(Boolean).join(" ").toLowerCase();
  return q.toLowerCase().split(/\s+/).every((w) => hay.includes(w));
}

export type Sort = "top" | "rising";

/** Validate the `sort` search param; anything unknown means Top. */
export function parseSort(v: string | null | undefined): Sort {
  return v === "rising" ? "rising" : "top";
}

/** Top: by heat, highest first. Ties keep their input order. */
export function sortTop<T extends Pick<TopicCard, "heat_score">>(topics: T[]): T[] {
  return [...topics].sort((a, b) => b.heat_score - a.heat_score);
}

/** Rising: only topics gaining heat (velocity > 0), fastest first; ties go to the hotter topic. */
export function sortRising<T extends Pick<TopicCard, "heat_score" | "velocity">>(topics: T[]): T[] {
  return topics
    .filter((t) => Number.isFinite(t.velocity) && t.velocity > 0)
    .sort((a, b) => b.velocity - a.velocity || b.heat_score - a.heat_score);
}

export function sortTopics<T extends Pick<TopicCard, "heat_score" | "velocity">>(topics: T[], sort: Sort): T[] {
  return sort === "rising" ? sortRising(topics) : sortTop(topics);
}
