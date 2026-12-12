// Type-only imports: the unit tests load this module directly with Node's type stripping.
import type { TopicCard } from "./types";

/** A topic is NEW for this long after first_seen. */
export const NEW_MS = 86400_000;

export interface RankedTopic extends TopicCard {
  rank: number;
  isNew: boolean;
  affects: boolean;
  why: string[];
}

/** Importance, or heat scaled down for topics scored before importance existed (so they sort below). */
export function scoreOf(t: Pick<TopicCard, "importance" | "heat_score">): number {
  return t.importance > 0 ? t.importance : t.heat_score / 10;
}

/**
 * Rank the radar list by importance (docs/importance.md): must-knows first, then importance. Topics
 * with neither importance nor heat are dropped. Ties keep the input order.
 */
export function rankTopics(topics: TopicCard[], interests: string[], now: number): RankedTopic[] {
  return topics
    .filter((t) => t.importance > 0 || t.heat_score > 0)
    .map((t, i) => ({ t, i }))
    .sort((a, b) => Number(b.t.must_know) - Number(a.t.must_know) || scoreOf(b.t) - scoreOf(a.t) || a.i - b.i)
    .map(({ t }, i) => {
      const seen = new Date(t.first_seen).getTime();
      return {
        ...t,
        rank: i + 1,
        isNew: Number.isFinite(seen) && now - seen < NEW_MS,
        affects: t.interest_tags.some((tag) => interests.includes(tag)),
        why: whyOf(t),
      };
    });
}

/** The plain-words reasons the ranking job stored, at most three, never empty strings. */
export function whyOf(t: Pick<TopicCard, "importance_parts">): string[] {
  const why = t.importance_parts?.why;
  return Array.isArray(why) ? why.filter((w): w is string => typeof w === "string" && w.trim() !== "").slice(0, 3) : [];
}

export function matchesQuery(t: TopicCard, q: string): boolean {
  if (!q) return true;
  const hay = [t.name, t.one_liner, t.category, ...t.glossaryTerms, t.topTake?.author, ...t.interest_tags]
    .filter(Boolean).join(" ").toLowerCase();
  return q.toLowerCase().split(/\s+/).every((w) => hay.includes(w));
}
