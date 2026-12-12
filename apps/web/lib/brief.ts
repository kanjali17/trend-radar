// Pure helpers for the daily brief and its RSS feed. Keep this module free of runtime imports
// (type-only imports are fine): the unit tests load it directly with Node's type stripping.
import type { Action, Cited, Verdict } from "./types";

export const DEFAULT_SITE_URL = "https://trend-radar-indol.vercel.app";

export interface BriefCite { n: number; url: string }
export interface BriefSentence { text: string; cites: BriefCite[] }
export interface BriefTrend {
  slug: string;
  name: string;
  one_liner: string | null;
  category: string | null;
  /** Plain-words reasons it is in the brief (importance_parts.why). */
  why: string[];
  updated_at: string;
  verdict: Verdict;
  action: Action | null;
  /** Sourced sentences only: each has at least one citation with a safe link. */
  sentences: BriefSentence[];
}

const isHttp = (u: string | null | undefined): u is string => !!u && /^https?:\/\//i.test(u);

/** Site origin without a trailing slash. Falls back to the default when the env value is unusable. */
export function siteOrigin(raw: string | undefined | null): string {
  const v = (raw ?? "").trim().replace(/\/+$/, "");
  return isHttp(v) ? v : DEFAULT_SITE_URL;
}

/**
 * The first sentences of a summary that survived the citation rule, each with numbered links to its
 * sources. A sentence whose sources have no usable link is dropped: an uncited sentence is never shown.
 */
export function briefSentences(
  summary: Cited[],
  num: Record<number, number>,
  urlById: Record<number, string | null | undefined>,
  max = 2,
): BriefSentence[] {
  const out: BriefSentence[] = [];
  for (const c of summary) {
    const seen = new Set<number>();
    const cites: BriefCite[] = [];
    for (const id of c.source_ids) {
      const n = num[id];
      const url = urlById[id];
      if (!n || !isHttp(url) || seen.has(n)) continue;
      seen.add(n);
      cites.push({ n, url });
    }
    if (!c.text?.trim() || cites.length === 0) continue;
    out.push({ text: c.text.trim(), cites: cites.sort((a, b) => a.n - b.n) });
    if (out.length >= max) break;
  }
  return out;
}

export interface BriefGroup { category: string; trends: BriefTrend[] }

/** Group trends by category in the given order (rank order is kept inside a group); no category goes last as "Other". */
export function groupByCategory(trends: BriefTrend[], order: readonly string[]): BriefGroup[] {
  const groups: BriefGroup[] = order.map((category) => ({ category, trends: [] }));
  const other: BriefGroup = { category: "Other", trends: [] };
  for (const t of trends) (groups.find((g) => g.category === t.category) ?? other).trends.push(t);
  return [...groups, other].filter((g) => g.trends.length > 0);
}

/** A category from the query string if it is one of the known ones (exact match), else null. */
export function parseCategory(raw: string | null | undefined, known: readonly string[]): string | null {
  return raw && known.includes(raw) ? raw : null;
}

/** Escape text for an XML element or attribute, and drop characters XML 1.0 cannot carry. */
export function xmlEscape(s: string): string {
  return s
    .replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F￾￿]/g, "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

export interface FeedItem { title: string; link: string; description: string; pubDate: string | null }

/** HTML (escaped again by renderFeed): the one-liner, then the first sourced sentence with links to its sources. */
function feedDescription(t: BriefTrend): string {
  const parts: string[] = [];
  if (t.one_liner?.trim()) parts.push(xmlEscape(t.one_liner.trim()));
  const s = t.sentences[0];
  if (s) parts.push(xmlEscape(s.text) + s.cites.map((c) => ` <a href="${xmlEscape(c.url)}">[${c.n}]</a>`).join(""));
  return parts.join(" ");
}

/** One feed item per trend: name, then the one-liner and the first sourced sentence (with its citations) as the description. */
export function buildFeedItems(trends: BriefTrend[], origin: string): FeedItem[] {
  return trends.map((t) => {
    const date = new Date(t.updated_at);
    return {
      title: t.name,
      link: `${origin}/t/${encodeURIComponent(t.slug)}`,
      description: feedDescription(t),
      pubDate: Number.isNaN(date.getTime()) ? null : date.toUTCString(),
    };
  });
}

export function renderFeed(opts: { title: string; link: string; selfLink: string; description: string; items: FeedItem[]; buildDate: Date }): string {
  const items = opts.items.map((i) => [
    "    <item>",
    `      <title>${xmlEscape(i.title)}</title>`,
    `      <link>${xmlEscape(i.link)}</link>`,
    `      <guid isPermaLink="true">${xmlEscape(i.link)}</guid>`,
    `      <description>${xmlEscape(i.description)}</description>`,
    ...(i.pubDate ? [`      <pubDate>${i.pubDate}</pubDate>`] : []),
    "    </item>",
  ].join("\n"));
  return [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
    "  <channel>",
    `    <title>${xmlEscape(opts.title)}</title>`,
    `    <link>${xmlEscape(opts.link)}</link>`,
    `    <description>${xmlEscape(opts.description)}</description>`,
    "    <language>en</language>",
    `    <lastBuildDate>${opts.buildDate.toUTCString()}</lastBuildDate>`,
    `    <atom:link href="${xmlEscape(opts.selfLink)}" rel="self" type="application/rss+xml"/>`,
    ...items,
    "  </channel>",
    "</rss>",
    "",
  ].join("\n");
}
