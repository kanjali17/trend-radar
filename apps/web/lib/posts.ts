/** Display helpers for breakout posts from different networks (Hacker News, Bluesky, X). */
import { fmtNum } from "./format";

type PostItem = {
  source?: string | null; author: string | null; author_followers: number | null;
  likes: number | null; reposts: number | null; views: number | null; score?: number | null; comments?: number | null;
};

const SITE: Record<string, string> = { hn: "HN", bsky: "Bluesky", x: "𝕏" };

export const siteName = (it: PostItem) => SITE[it.source ?? "x"] ?? "the original site";

export const handleOf = (it: PostItem) =>
  !it.author ? "" : it.source === "hn" ? it.author : `@${it.author.replace(/^@/, "")}`;

/** "1.2K followers · Small account" / "42 karma · New account". */
export function audienceLine(it: PostItem): { text: string; small: boolean; tag: string } {
  if (it.source === "hn") {
    const k = it.author_followers;
    return { text: k == null ? "HN user" : `${fmtNum(k)} karma`, small: (k ?? 0) < 1_000, tag: "Low-karma account" };
  }
  return { text: `${fmtNum(it.author_followers)} followers`, small: (it.author_followers ?? 0) < 10_000, tag: "Small account" };
}

export function engagementLine(it: PostItem): string {
  if (it.source === "hn") return `▲ ${fmtNum(it.score)} points · ${fmtNum(it.comments)} comments`;
  const views = it.views ? ` · ${fmtNum(it.views)} views` : "";
  return `♥ ${fmtNum(it.likes)} · ↻ ${fmtNum(it.reposts)}${views}`;
}

/** The post's own words: HN stories show their title (the body starts with the linked URL). */
export function postText(it: { source?: string | null; title: string | null; body: string | null }): string {
  if (it.source === "hn") return it.title ?? "";
  return (it.body ?? it.title ?? "").split("\n")[0];
}

/** Links the post points to (HN: the story URL; Bluesky/X: links appended to the body). */
export function postLinks(it: { body: string | null }): string[] {
  return (it.body ?? "").split("\n").slice(1).filter((l) => /^https?:\/\//.test(l.trim())).map((l) => l.trim())
    .concat(/^https?:\/\//.test((it.body ?? "").split("\n")[0]) ? [(it.body ?? "").split("\n")[0].trim()] : [])
    .filter((v, i, a) => a.indexOf(v) === i);
}
