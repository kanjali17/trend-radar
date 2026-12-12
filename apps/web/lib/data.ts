import { cacheLife, cacheTag } from "next/cache";
import { db } from "./supabase";
import {
  citedText, normalizeExplainer, numberInOrder, numberSources, presentClaimCheck, presentExplainer,
} from "./citations";
import type { BreakoutCard, Explainer, Source, TopicCard, TopicRow } from "./types";
import type { MoodRow, SignalPost } from "./signal";

export const SIGNAL_POST_COLS =
  "id,topic_id,source,url,text,author_handle,author_name,role,tier,credibility,sourced,reasons,stance,stance_quote,likes,reposts,posted_at";

const TOPIC_COLS =
  "id,slug,name,one_liner,category,first_seen,heat_score,velocity,status,source_count,interest_tags,updated_at";

/**
 * Supabase results, loosely typed. The client has no generated DB types, so `data` is cast once
 * here to the row shape the caller selected.
 */
type Res = { data: unknown; error: { message: string } | null };
type Q = { range: (a: number, b: number) => PromiseLike<Res> };

function fail(what: string, error: { message: string }): never {
  throw new Error(`${what}: ${error.message}`);
}

/** Rows of a list query; throws on a database error so an outage is never cached as "no data". */
function rows<T>(res: Res, what: string): T[] {
  if (res.error) fail(what, res.error);
  return (res.data ?? []) as T[];
}

/** One row (maybeSingle); null only when the row is genuinely missing. Throws on a database error. */
function row<T>(res: Res, what: string): T | null {
  if (res.error) fail(what, res.error);
  return (res.data ?? null) as T | null;
}

/** PostgREST caps responses at 1000 rows; page through. */
async function all<T>(what: string, query: () => Q, page = 1000, max = 20000): Promise<T[]> {
  const out: T[] = [];
  for (let from = 0; from < max; from += page) {
    const data = rows<T>(await query().range(from, from + page - 1), what);
    out.push(...data);
    if (data.length < page) break;
  }
  return out;
}

/** Group rows by a key. */
function groupBy<T, K>(xs: T[], key: (x: T) => K): Map<K, T[]> {
  const m = new Map<K, T[]>();
  for (const x of xs) {
    const k = key(x);
    const arr = m.get(k);
    if (arr) arr.push(x);
    else m.set(k, [x]);
  }
  return m;
}

function daysAgo(n: number) {
  return new Date(Date.now() - n * 86400_000).toISOString();
}

export interface RadarData {
  configured: boolean;
  error?: boolean;
  topics: TopicCard[];
  breakouts: BreakoutCard[];
  lastUpdated: string | null;
}

export async function getRadar(): Promise<RadarData> {
  "use cache";
  cacheLife("minutes");
  cacheTag("radar");
  const supa = db();
  if (!supa) return { configured: false, topics: [], breakouts: [], lastUpdated: null };
  try {
    return await loadRadar(supa);
  } catch (err) {
    console.error("getRadar failed", err);
    cacheLife("seconds"); // the shortest cacheLife call wins: don't keep an outage around for minutes
    return { configured: true, error: true, topics: [], breakouts: [], lastUpdated: null };
  }
}

/** Explainer columns the Radar needs to apply the same citation rule as the Trend page. */
const RADAR_EXPLAINER_COLS =
  "topic_id,summary,legit_verdict,legit_confidence,legit_rows,action,action_url,action_reason,action_source_ids,takes,glossary";

async function loadRadar(supa: NonNullable<ReturnType<typeof db>>): Promise<RadarData> {
  // Heat-0 topics are dead weight: never list them.
  const topics = await all<TopicRow>("topics", () =>
    supa.from("topics").select(TOPIC_COLS).gte("source_count", 2).gt("heat_score", 0).order("heat_score", { ascending: false }),
  );
  const ids = topics.map((t) => t.id);
  const [snaps, explainers, srcs, run, breakouts] = await Promise.all([
    ids.length
      ? all<{ topic_id: number; taken_at: string; heat_score: number }>("snapshots", () =>
          supa.from("snapshots").select("topic_id,taken_at,heat_score").in("topic_id", ids)
            .gte("taken_at", daysAgo(30)).order("taken_at"))
      : Promise.resolve([]),
    ids.length
      ? all<Explainer>("explainers", () => supa.from("explainers").select(RADAR_EXPLAINER_COLS).in("topic_id", ids))
      : Promise.resolve([]),
    ids.length
      ? all<Pick<Source, "id" | "topic_id" | "kind">>("sources", () =>
          supa.from("sources").select("id,topic_id,kind").in("topic_id", ids).order("id"))
      : Promise.resolve([]),
    supa.from("job_runs").select("finished_at").eq("job", "trends").eq("ok", true)
      .order("finished_at", { ascending: false }).limit(1),
    getBreakouts(),
  ]);

  const sparkBy = groupBy(snaps, (s) => s.topic_id);
  const srcBy = groupBy(srcs, (s) => s.topic_id);
  const exBy = new Map(explainers.map((e) => [e.topic_id, e]));
  const cards: TopicCard[] = topics.map((t) => {
    const ex = exBy.get(t.id) ?? null;
    // Same rule as the Trend page (lib/citations.ts presentExplainer), so badge/action/take match it.
    const p = presentExplainer(ex, numberSources(srcBy.get(t.id) ?? []).num);
    return {
      ...t,
      spark: (sparkBy.get(t.id) ?? []).map((s) => ({ t: s.taken_at, h: s.heat_score })),
      legit: p.verdict,
      action: p.action,
      topTake: p.topTake,
      glossaryTerms: p.glossary.map((g) => g.term),
    };
  });
  return {
    configured: true,
    topics: cards,
    breakouts,
    lastUpdated: rows<{ finished_at: string | null }>(run, "job_runs")[0]?.finished_at ?? null,
  };
}

const BREAKOUT_COLS =
  "id,breakout_ratio,verdict,claim_summary,claim_summary_source_ids,context,claim_rows,hourly_engagement,topic_id,detected_at," +
  "item:items(source,url,title,body,author,author_followers,likes,reposts,views,score,comments,posted_at)";

export async function getBreakouts(): Promise<BreakoutCard[]> {
  "use cache";
  cacheLife("minutes");
  cacheTag("breakouts");
  const supa = db();
  if (!supa) return [];
  const list = rows<BreakoutCard>(
    await supa.from("breakouts").select(BREAKOUT_COLS)
      .gte("detected_at", daysAgo(1)).order("breakout_ratio", { ascending: false }).limit(10),
    "breakouts",
  );
  if (!list.length) return [];
  const srcs = rows<Pick<Source, "id" | "breakout_id">>(
    await supa.from("sources").select("id,breakout_id").in("breakout_id", list.map((b) => b.id)).order("id"),
    "breakout sources",
  );
  const srcBy = groupBy(srcs, (s) => s.breakout_id);
  return list.map((b) => withClaimCheck(b, srcBy.get(b.id) ?? []));
}

/**
 * Apply the Breakout page's rule (lib/citations.ts presentClaimCheck): keep only claim rows whose
 * sources exist, downgrade the verdict to "unverified" when none survive, and drop an uncited
 * claim summary.
 */
function withClaimCheck(b: BreakoutCard, sources: Pick<Source, "id">[]): BreakoutCard {
  const p = presentClaimCheck(b, numberInOrder(sources));
  return {
    ...b, claim_rows: p.rows, verdict: p.verdict, claim_summary: p.claimSummary, claim_summary_source_ids: p.claimSummaryIds,
  };
}

export interface TopicDetail {
  topic: TopicRow;
  explainer: Explainer | null;
  sources: Source[];
  snapshots: { t: string; h: number }[];
  related: Pick<TopicRow, "id" | "slug" | "name" | "heat_score">[];
  breakouts: { id: number; title: string | null; author: string | null }[];
  /** The Signal: daily mood rows (oldest first) and the credible posts behind them. */
  voices: { moods: MoodRow[]; posts: SignalPost[] };
}

export async function getTopic(slug: string): Promise<TopicDetail | null> {
  "use cache";
  cacheLife("minutes");
  cacheTag(`topic:${slug}`);
  const supa = db();
  if (!supa) return null;
  const t = row<TopicRow>(await supa.from("topics").select(TOPIC_COLS).eq("slug", slug).maybeSingle(), "topic");
  if (!t) return null;
  const [ex, srcRes, snaps, brk, moodRes, postRes] = await Promise.all([
    supa.from("explainers").select("*").eq("topic_id", t.id).maybeSingle(),
    supa.from("sources").select("*").eq("topic_id", t.id).order("id"),
    all<{ taken_at: string; heat_score: number }>("snapshots", () =>
      supa.from("snapshots").select("taken_at,heat_score").eq("topic_id", t.id)
        .gte("taken_at", daysAgo(30)).order("taken_at")),
    supa.from("breakouts").select("id,item:items(title,author)").eq("topic_id", t.id).limit(5),
    supa.from("topic_mood").select("topic_id,day,positive,mixed,skeptical,neutral,kept,seen,receipt")
      .eq("topic_id", t.id).gte("day", daysAgo(14).slice(0, 10)).order("day"),
    supa.from("signal_posts").select(SIGNAL_POST_COLS).eq("topic_id", t.id).gte("captured_at", daysAgo(7))
      .order("credibility", { ascending: false }).limit(40),
  ]);
  const sources = rows<Source>(srcRes, "sources");
  // Unsourced elements dropped; verdict/action set by the same rule the Radar uses.
  const explainer = normalizeExplainer(row<Explainer>(ex, "explainer"), numberSources(sources).num);
  const relIds = explainer?.related_topic_ids ?? [];
  const related = relIds.length
    ? rows<TopicDetail["related"][number]>(
        await supa.from("topics").select("id,slug,name,heat_score").in("id", relIds), "related topics")
    : [];
  return {
    topic: t,
    explainer,
    sources,
    snapshots: snaps.map((s) => ({ t: s.taken_at, h: s.heat_score })),
    related,
    breakouts: rows<{ id: number; item: { title: string | null; author: string | null } | null }>(brk, "topic breakouts")
      .map((b) => ({ id: b.id, title: b.item?.title ?? null, author: b.item?.author ?? null })),
    // Optional: a Signal read failing must never take the trend page, brief or feed down with it.
    voices: {
      moods: moodRes.error ? (console.error("topic mood", moodRes.error.message), []) : (moodRes.data ?? []) as MoodRow[],
      posts: postRes.error ? (console.error("signal posts", postRes.error.message), []) : (postRes.data ?? []) as SignalPost[],
    },
  };
}

export interface BreakoutDetail {
  breakout: BreakoutCard;
  sources: Source[];
  topic: Pick<TopicRow, "slug" | "name"> | null;
}

export async function getBreakout(id: number): Promise<BreakoutDetail | null> {
  "use cache";
  cacheLife("minutes");
  cacheTag(`breakout:${id}`);
  const supa = db();
  if (!supa) return null;
  const b = row<BreakoutCard>(await supa.from("breakouts").select(BREAKOUT_COLS).eq("id", id).maybeSingle(), "breakout");
  if (!b) return null;
  const [srcRes, topicRes] = await Promise.all([
    supa.from("sources").select("*").eq("breakout_id", id).order("id"),
    b.topic_id
      ? supa.from("topics").select("slug,name").eq("id", b.topic_id).maybeSingle()
      : Promise.resolve({ data: null, error: null }),
  ]);
  const sources = rows<Source>(srcRes, "breakout sources");
  return {
    breakout: withClaimCheck(b, sources),
    sources,
    topic: row<NonNullable<BreakoutDetail["topic"]>>(topicRes, "breakout topic"),
  };
}

export interface Review {
  id: number;
  verdict_then: string | null;
  outcome_now: "stuck" | "faded" | "too_early" | "held" | "overstated";
  evidence: string | null;
  evidence_url: string | null;
  reviewed_at: string;
  topic: { slug: string; name: string } | null;
  breakout: { id: number; claim_summary: string | null; claim_summary_source_ids?: number[] | null } | null;
}

export async function getScorecard(): Promise<{ configured: boolean; error?: boolean; reviews: Review[]; firstRun: string | null }> {
  "use cache";
  cacheLife("hours");
  cacheTag("scorecard");
  const supa = db();
  if (!supa) return { configured: false, reviews: [], firstRun: null };
  const [rev, first] = await Promise.all([
    supa.from("verdict_reviews")
      .select("id,verdict_then,outcome_now,evidence,evidence_url,reviewed_at,topic:topics(slug,name)," +
        "breakout:breakouts(id,claim_summary,claim_summary_source_ids)")
      .gte("reviewed_at", daysAgo(35)).order("reviewed_at", { ascending: false }),
    supa.from("job_runs").select("started_at").eq("job", "trends").order("started_at").limit(1),
  ]);
  try {
    return {
      configured: true,
      reviews: await withCitedClaims(supa, rows<Review>(rev, "verdict_reviews")),
      firstRun: rows<{ started_at: string | null }>(first, "first job run")[0]?.started_at ?? null,
    };
  } catch (err) {
    // Not thrown: /scorecard is prerendered, and a DB blip at build time must not fail the deploy.
    console.error("getScorecard failed", err);
    cacheLife("seconds"); // shortest cacheLife wins: an outage is not cached for hours
    return { configured: true, error: true, reviews: [], firstRun: null };
  }
}

/** Null out breakout claim summaries whose source ids are missing or not stored for that breakout. */
async function withCitedClaims(supa: NonNullable<ReturnType<typeof db>>, reviews: Review[]): Promise<Review[]> {
  const ids = [...new Set(reviews.flatMap((r) => (r.breakout ? [r.breakout.id] : [])))];
  if (!ids.length) return reviews;
  const srcs = rows<Pick<Source, "id" | "breakout_id">>(
    await supa.from("sources").select("id,breakout_id").in("breakout_id", ids).order("id"), "scorecard breakout sources");
  const srcBy = groupBy(srcs, (s) => s.breakout_id);
  return reviews.map((r) => {
    if (!r.breakout) return r;
    const num = numberInOrder(srcBy.get(r.breakout.id) ?? []);
    const { text, ids: cited } = citedText(r.breakout.claim_summary, r.breakout.claim_summary_source_ids, num);
    return { ...r, breakout: { ...r.breakout, claim_summary: text, claim_summary_source_ids: cited } };
  });
}

export async function getLastUpdated(): Promise<string | null> {
  "use cache";
  cacheLife("minutes");
  const supa = db();
  if (!supa) return null;
  const { data, error } = await supa.from("job_runs").select("finished_at").eq("job", "trends").eq("ok", true)
    .order("finished_at", { ascending: false }).limit(1);
  if (error) {
    cacheLife("seconds"); // don't cache an outage as "never updated" for minutes
    return null;
  }
  return (data as { finished_at: string | null }[] | null)?.[0]?.finished_at ?? null;
}
