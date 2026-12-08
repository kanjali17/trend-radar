import type { Range, TopicCard } from "./types";

export const RANGE_MS: Record<Range, number> = { "24h": 86400_000, "7d": 7 * 86400_000, "30d": 30 * 86400_000 };

/** Heat at (or just before) a moment, from a topic's snapshots. */
export function heatAt(t: TopicCard, at: number): number | null {
  let best: number | null = null;
  for (const s of t.spark) {
    if (new Date(s.t).getTime() <= at) best = s.h;
    else break;
  }
  return best;
}

export interface RankedTopic extends TopicCard {
  rank: number;
  movement: { kind: "new" } | { kind: "up" | "down" | "same"; n: number };
  rise: number;
  window: number[];
  affects: boolean;
}

export function rankTopics(topics: TopicCard[], range: Range, interests: string[], now: number): RankedTopic[] {
  const start = now - RANGE_MS[range];
  const sorted = [...topics].sort((a, b) => b.heat_score - a.heat_score);
  const prevHeat = new Map(topics.map((t) => [t.id, heatAt(t, start)]));
  const prevRanked = topics.filter((t) => prevHeat.get(t.id) != null)
    .sort((a, b) => (prevHeat.get(b.id) ?? 0) - (prevHeat.get(a.id) ?? 0));
  const prevRank = new Map(prevRanked.map((t, i) => [t.id, i + 1]));
  return sorted.map((t, i) => {
    const rank = i + 1;
    const pr = prevRank.get(t.id);
    const isNew = pr == null || new Date(t.first_seen).getTime() > start;
    const movement: RankedTopic["movement"] = isNew
      ? { kind: "new" }
      : pr! > rank ? { kind: "up", n: pr! - rank } : pr! < rank ? { kind: "down", n: rank - pr! } : { kind: "same", n: 0 };
    const window = t.spark.filter((s) => new Date(s.t).getTime() >= start).map((s) => s.h);
    return {
      ...t,
      rank,
      movement,
      rise: t.heat_score - (prevHeat.get(t.id) ?? 0),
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
