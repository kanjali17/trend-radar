// Type-only imports: the unit tests load this module directly with Node's type stripping.
import type { RankedTopic } from "./radar";

/** The most a personal match can multiply a story's importance (docs/importance.md, personalization). */
export const MAX_BOOST = 1.5;

// Same as scoreOf in radar.ts, repeated because the unit tests load this file without a bundler.
const importanceOf = (t: Pick<RankedTopic, "importance" | "heat_score">) =>
  t.importance > 0 ? t.importance : t.heat_score / 10;

/**
 * Order personal matches by importance, nudged by how strongly each one matches the reader.
 * `score` is personalize()'s match strength (5 for a follow, 4 for a direct pick, less for weaker
 * hints, +6 when it changed since the last visit); it maps to a boost of up to ×1.5. So a match can
 * pass a story only if that story is less than 1.5× as important, a must-know always comes first,
 * and a weak story is never lifted above a much stronger one.
 */
export function byImportance<T extends { t: RankedTopic; score: number }>(entries: T[]): T[] {
  const key = (e: T) => importanceOf(e.t) * (1 + (MAX_BOOST - 1) * Math.min(1, Math.max(0, e.score) / 5));
  return entries
    .map((e) => ({ e, k: key(e) }))
    .sort((a, b) => Number(b.e.t.must_know) - Number(a.e.t.must_know) || b.k - a.k || a.e.t.rank - b.e.t.rank)
    .map(({ e }) => e);
}
