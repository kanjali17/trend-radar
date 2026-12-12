import { cacheLife, cacheTag } from "next/cache";
import { getRadar, getTopic } from "./data";
import { presentExplainer, numberSources } from "./citations";
import { briefSentences, type BriefTrend } from "./brief";
import { whyOf } from "./radar";

/** How many top topics we look at; the brief and the feed show the ones with a sourced summary. */
const CANDIDATES = 20;

export interface BriefData {
  configured: boolean;
  error?: boolean;
  /** When this brief was built (it is cached for a few minutes). */
  generatedAt: string;
  trends: BriefTrend[];
}

/**
 * Most important topics that have at least one cited summary sentence, in Radar order. Reuses getRadar and
 * getTopic, so the verdict, action and citations follow the same rule as the Radar and Trend page.
 */
export async function getBrief(): Promise<BriefData> {
  "use cache";
  cacheLife("minutes");
  cacheTag("radar");
  const generatedAt = new Date().toISOString();
  try {
    const radar = await getRadar();
    if (!radar.configured) return { configured: false, generatedAt, trends: [] };
    if (radar.error) throw new Error("radar unavailable");
    const details = await Promise.all(radar.topics.slice(0, CANDIDATES).map((t) => getTopic(t.slug)));
    const trends: BriefTrend[] = [];
    for (const d of details) {
      if (!d?.explainer) continue;
      const { num } = numberSources(d.sources);
      const p = presentExplainer(d.explainer, num);
      const urlById = Object.fromEntries(d.sources.map((s) => [s.id, s.url]));
      const sentences = briefSentences(p.summary, num, urlById);
      if (sentences.length === 0) continue;
      trends.push({
        slug: d.topic.slug,
        name: d.topic.name,
        one_liner: d.topic.one_liner,
        category: d.topic.category,
        why: whyOf(d.topic),
        updated_at: d.topic.updated_at,
        verdict: p.verdict,
        action: p.action,
        sentences,
      });
    }
    return { configured: true, generatedAt, trends };
  } catch (err) {
    console.error("getBrief failed", err);
    cacheLife("seconds"); // don't keep an outage around for minutes
    return { configured: true, error: true, generatedAt, trends: [] };
  }
}
