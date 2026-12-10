import { cacheLife, cacheTag } from "next/cache";
import { db } from "./supabase";
import type {
  BreakoutCard, Explainer, Source, TopicCard, TopicRow, Verdict,
} from "./types";

const TOPIC_COLS =
  "id,slug,name,one_liner,category,first_seen,heat_score,velocity,status,source_count,interest_tags,updated_at";

type Q = { range: (a: number, b: number) => PromiseLike<{ data: unknown[] | null; error: unknown }> };

/** PostgREST caps responses at 1000 rows; page through. */
async function all<T>(query: () => Q, page = 1000, max = 20000): Promise<T[]> {
  const out: T[] = [];
  for (let from = 0; from < max; from += page) {
    const { data, error } = await query().range(from, from + page - 1);
    if (error) throw error;
    out.push(...((data ?? []) as T[]));
    if (!data || data.length < page) break;
  }
  return out;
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
    return { configured: true, error: true, topics: [], breakouts: [], lastUpdated: null };
  }
}

async function loadRadar(supa: NonNullable<ReturnType<typeof db>>): Promise<RadarData> {

  const topics = await all<TopicRow>(() =>
    supa.from("topics").select(TOPIC_COLS).gte("source_count", 2).order("heat_score", { ascending: false }) as unknown as Q,
  );
  const ids = topics.map((t) => t.id);
  const [snaps, explainers, run, breakouts] = await Promise.all([
    ids.length
      ? all<{ topic_id: number; taken_at: string; heat_score: number }>(() =>
          supa.from("snapshots").select("topic_id,taken_at,heat_score").in("topic_id", ids)
            .gte("taken_at", daysAgo(30)).order("taken_at") as unknown as Q)
      : Promise.resolve([]),
    ids.length
      ? all<Pick<Explainer, "topic_id" | "legit_verdict" | "action" | "takes" | "glossary">>(() =>
          supa.from("explainers").select("topic_id,legit_verdict,action,takes,glossary").in("topic_id", ids) as unknown as Q)
      : Promise.resolve([]),
    supa.from("job_runs").select("finished_at").eq("job", "trends").eq("ok", true)
      .order("finished_at", { ascending: false }).limit(1),
    getBreakouts(),
  ]);

  const sparkBy = new Map<number, { t: string; h: number }[]>();
  for (const s of snaps) {
    const arr = sparkBy.get(s.topic_id) ?? [];
    arr.push({ t: s.taken_at, h: s.heat_score });
    sparkBy.set(s.topic_id, arr);
  }
  const exBy = new Map(explainers.map((e) => [e.topic_id, e]));
  const cards: TopicCard[] = topics.map((t) => {
    const ex = exBy.get(t.id);
    const takes = ex?.takes ?? [];
    return {
      ...t,
      spark: sparkBy.get(t.id) ?? [],
      legit: (ex?.legit_verdict ?? "too_early") as Verdict,
      action: ex?.action ?? null,
      topTake: takes.find((k) => k.side === "bull") ?? takes[0] ?? null,
      glossaryTerms: (ex?.glossary ?? []).map((g) => g.term),
    };
  });
  return {
    configured: true,
    topics: cards,
    breakouts,
    lastUpdated: run.data?.[0]?.finished_at ?? null,
  };
}

const BREAKOUT_COLS =
  "id,breakout_ratio,verdict,claim_summary,context,claim_rows,hourly_engagement,topic_id,detected_at," +
  "item:items(source,url,title,body,author,author_followers,likes,reposts,views,score,comments,posted_at)";

export async function getBreakouts(): Promise<BreakoutCard[]> {
  "use cache";
  cacheLife("minutes");
  cacheTag("breakouts");
  const supa = db();
  if (!supa) return [];
  const { data, error } = await supa.from("breakouts").select(BREAKOUT_COLS)
    .gte("detected_at", daysAgo(1)).order("breakout_ratio", { ascending: false }).limit(10);
  if (error) throw error;
  return (data ?? []) as unknown as BreakoutCard[];
}

export interface TopicDetail {
  topic: TopicRow;
  explainer: Explainer | null;
  sources: Source[];
  snapshots: { t: string; h: number }[];
  related: Pick<TopicRow, "id" | "slug" | "name" | "heat_score">[];
  breakouts: { id: number; title: string | null; author: string | null }[];
}

export async function getTopic(slug: string): Promise<TopicDetail | null> {
  "use cache";
  cacheLife("minutes");
  cacheTag(`topic:${slug}`);
  const supa = db();
  if (!supa) return null;
  const { data: topic } = await supa.from("topics").select(TOPIC_COLS).eq("slug", slug).maybeSingle();
  if (!topic) return null;
  const t = topic as TopicRow;
  const [ex, sources, snaps, brk] = await Promise.all([
    supa.from("explainers").select("*").eq("topic_id", t.id).maybeSingle(),
    supa.from("sources").select("*").eq("topic_id", t.id).order("id"),
    all<{ taken_at: string; heat_score: number }>(() =>
      supa.from("snapshots").select("taken_at,heat_score").eq("topic_id", t.id)
        .gte("taken_at", daysAgo(30)).order("taken_at") as unknown as Q),
    supa.from("breakouts").select("id,item:items(title,author)").eq("topic_id", t.id).limit(5),
  ]);
  const explainer = (ex.data as Explainer | null) ?? null;
  const relIds = explainer?.related_topic_ids ?? [];
  const related = relIds.length
    ? ((await supa.from("topics").select("id,slug,name,heat_score").in("id", relIds)).data ?? [])
    : [];
  return {
    topic: t,
    explainer,
    sources: (sources.data ?? []) as Source[],
    snapshots: snaps.map((s) => ({ t: s.taken_at, h: s.heat_score })),
    related: related as TopicDetail["related"],
    breakouts: ((brk.data ?? []) as unknown as { id: number; item: { title: string | null; author: string | null } }[])
      .map((b) => ({ id: b.id, title: b.item?.title ?? null, author: b.item?.author ?? null })),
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
  const { data } = await supa.from("breakouts").select(BREAKOUT_COLS).eq("id", id).maybeSingle();
  if (!data) return null;
  const b = data as unknown as BreakoutCard;
  const [sources, topic] = await Promise.all([
    supa.from("sources").select("*").eq("breakout_id", id).order("id"),
    b.topic_id
      ? supa.from("topics").select("slug,name").eq("id", b.topic_id).maybeSingle()
      : Promise.resolve({ data: null }),
  ]);
  return {
    breakout: b,
    sources: (sources.data ?? []) as Source[],
    topic: (topic.data as BreakoutDetail["topic"]) ?? null,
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
  breakout: { id: number; claim_summary: string | null } | null;
}

export async function getScorecard(): Promise<{ configured: boolean; reviews: Review[]; firstRun: string | null }> {
  "use cache";
  cacheLife("hours");
  cacheTag("scorecard");
  const supa = db();
  if (!supa) return { configured: false, reviews: [], firstRun: null };
  const [rev, first] = await Promise.all([
    supa.from("verdict_reviews")
      .select("id,verdict_then,outcome_now,evidence,evidence_url,reviewed_at,topic:topics(slug,name),breakout:breakouts(id,claim_summary)")
      .gte("reviewed_at", daysAgo(35)).order("reviewed_at", { ascending: false }),
    supa.from("job_runs").select("started_at").eq("job", "trends").order("started_at").limit(1),
  ]);
  return {
    configured: true,
    reviews: (rev.data ?? []) as unknown as Review[],
    firstRun: first.data?.[0]?.started_at ?? null,
  };
}

export async function getLastUpdated(): Promise<string | null> {
  "use cache";
  cacheLife("minutes");
  const supa = db();
  if (!supa) return null;
  const { data, error } = await supa.from("job_runs").select("finished_at").eq("job", "trends").eq("ok", true)
    .order("finished_at", { ascending: false }).limit(1);
  if (error) return null;
  return data?.[0]?.finished_at ?? null;
}
