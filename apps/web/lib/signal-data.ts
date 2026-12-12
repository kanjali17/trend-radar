import { cacheLife, cacheTag } from "next/cache";
import { db } from "./supabase";
import { getRadar, SIGNAL_POST_COLS as POST_COLS } from "./data";
import { bestPair, type Mood, type MoodRow, type SignalPost, type SignalRun } from "./signal";
import type { TopicCard } from "./types";
import { LAB_COLS, type LabPost } from "./labs";

export interface SignalCard {
  topic: TopicCard;
  mood: Mood;
  /** Mood on the most recent earlier day with data, for the shift chip. */
  prev: Mood | null;
  /** Daily mood scores, oldest first, for the small trend line. */
  history: { day: string; mood: Mood }[];
  kept: number;
  seen: number;
  receipt: Record<string, number>;
  pos: SignalPost | null;
  neg: SignalPost | null;
  posts: SignalPost[];
}

export interface SignalData {
  configured: boolean;
  error?: boolean;
  cards: SignalCard[];
  run: SignalRun | null;
}


function daysAgo(n: number) {
  return new Date(Date.now() - n * 86400_000).toISOString().slice(0, 10);
}

/** Trends with a mood, in heat order, each with its best post per side and the run's receipt. */
export async function getSignal(): Promise<SignalData> {
  "use cache";
  cacheLife("minutes");
  cacheTag("radar");
  const supa = db();
  if (!supa) return { configured: false, cards: [], run: null };
  try {
    const radar = await getRadar();
    if (radar.error) throw new Error("radar unavailable");
    const byId = new Map(radar.topics.map((t) => [t.id, t]));
    const ids = [...byId.keys()].slice(0, 60);
    if (!ids.length) return { configured: true, cards: [], run: null };
    const [moods, runs] = await Promise.all([
      supa.from("topic_mood").select("topic_id,day,positive,mixed,skeptical,neutral,kept,seen,receipt")
        .in("topic_id", ids).gte("day", daysAgo(8)).order("day"),
      supa.from("signal_runs").select("ran_at,seen,kept,receipt,sources").order("ran_at", { ascending: false }).limit(1),
    ]);
    for (const r of [moods, runs]) if (r.error) throw new Error(r.error.message);
    const run = ((runs.data ?? []) as SignalRun[])[0] ?? null;
    // Only trends scored in the latest run count as today's; older rows are history.
    const runDay = run?.ran_at?.slice(0, 10) ?? null;
    const todays = new Set(((moods.data ?? []) as MoodRow[]).filter((m) => m.day === runDay && m.kept > 0).map((m) => m.topic_id));
    const liveIds = ids.filter((id) => todays.has(id));
    // Per topic, so one topic's many posts never crowd out another's.
    const perTopic = await Promise.all(liveIds.map((id) =>
      supa.from("signal_posts").select(POST_COLS).eq("topic_id", id).gte("captured_at", daysAgo(3))
        .order("credibility", { ascending: false }).limit(25)));
    for (const r of perTopic) if (r.error) throw new Error(r.error.message);
    const posts = { data: perTopic.flatMap((r) => (r.data ?? []) as SignalPost[]) };
    const moodBy = new Map<number, MoodRow[]>();
    for (const m of (moods.data ?? []) as MoodRow[]) {
      if (!m.kept) continue;
      (moodBy.get(m.topic_id) ?? moodBy.set(m.topic_id, []).get(m.topic_id)!).push(m);
    }
    const postsBy = new Map<number, SignalPost[]>();
    for (const p of (posts.data ?? []) as SignalPost[]) {
      (postsBy.get(p.topic_id) ?? postsBy.set(p.topic_id, []).get(p.topic_id)!).push(p);
    }
    const cards: SignalCard[] = [];
    const dayBefore = runDay ? new Date(Date.parse(runDay) - 86400_000).toISOString().slice(0, 10) : null;
    for (const id of liveIds) {
      const rows = moodBy.get(id);
      const topic = byId.get(id);
      const cur = rows?.find((r) => r.day === runDay);
      if (!rows || !cur || !topic) continue;
      const prevRow = rows.find((r) => r.day === dayBefore) ?? null;
      const tp = postsBy.get(id) ?? [];
      const { pos, neg } = bestPair(tp);
      cards.push({
        topic,
        mood: cur,
        prev: prevRow,
        history: rows.map((r) => ({ day: r.day, mood: r })),
        kept: cur.kept,
        seen: cur.seen,
        receipt: cur.receipt ?? {},
        pos, neg,
        posts: tp,
      });
    }
    return { configured: true, cards, run };
  } catch (err) {
    console.error("getSignal failed", err);
    cacheLife("seconds");
    return { configured: true, error: true, cards: [], run: null };
  }
}

/** Official company posts from the last two days, newest first. Empty (not an error page) on failure. */
export async function getLabs(): Promise<LabPost[]> {
  "use cache";
  cacheLife("minutes");
  cacheTag("radar");
  const supa = db();
  if (!supa) return [];
  try {
    const since = new Date(Date.now() - 48 * 3600_000).toISOString();
    const { data, error } = await supa.from("lab_posts").select(LAB_COLS)
      .gte("posted_at", since).order("posted_at", { ascending: false }).limit(80);
    if (error) throw new Error(error.message);
    return (data ?? []) as LabPost[];
  } catch (err) {
    console.error("getLabs failed", err);         // the lane is optional: never take the Signal page down
    cacheLife("seconds");
    return [];
  }
}
