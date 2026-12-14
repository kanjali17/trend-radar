import type { Source } from "./types";

/** An item as stored by the trends job: one post, thread, repo, model, paper or article in a topic. */
export interface CoverageItem {
  source: string;
  url: string;
  title: string | null;
  author: string | null;
  posted_at: string | null;
  score: number | null;
  comments: number | null;
  stars: number | null;
}

const KIND: Record<string, Source["kind"]> = {
  rss: "origin", news: "origin", github: "primary", hf: "primary", arxiv: "primary",
  hn: "discussion", reddit: "discussion", x: "post", bsky: "post",
};
const SITE: Record<string, string> = { hn: "Hacker News", reddit: "Reddit", github: "GitHub", hf: "Hugging Face", arxiv: "arXiv" };
const ORDER: Source["kind"][] = ["origin", "primary", "discussion", "post", "x_post"];

function engagement(it: CoverageItem): string | null {
  if (it.stars) return `${it.stars.toLocaleString("en-US")} stars`;
  if (it.comments) return `${it.comments.toLocaleString("en-US")} comments`;
  if (it.score) return `${it.score.toLocaleString("en-US")} points`;
  return null;
}

/**
 * A topic's own stored items as numbered sources, for a trend page whose explainer isn't written yet,
 * so every story in the list opens onto real links. Headlines are the sources' own words; nothing here
 * is generated. Negative ids never collide with stored source rows and are never cited.
 */
export function sourcesFromItems(items: CoverageItem[], topicId: number, limit = 12): Source[] {
  const seen = new Set<string>();
  const score = (it: CoverageItem) => (it.stars ?? 0) + (it.comments ?? 0) + (it.score ?? 0);
  return items
    .filter((it) => it.url && !seen.has(it.url) && seen.add(it.url))
    .sort((a, b) => ORDER.indexOf(KIND[a.source] ?? "discussion") - ORDER.indexOf(KIND[b.source] ?? "discussion")
      || score(b) - score(a))
    .slice(0, limit)
    .map((it, i) => ({
      id: -(i + 1), topic_id: topicId, breakout_id: null, kind: KIND[it.source] ?? "discussion",
      title: it.title, site: SITE[it.source] ?? null, author: it.author, url: it.url,
      published_at: it.posted_at, engagement: engagement(it), captured_at: it.posted_at ?? "", available: true,
    }));
}
