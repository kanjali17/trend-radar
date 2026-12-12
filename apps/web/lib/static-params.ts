import { db } from "./supabase";

/**
 * Which trend and breakout pages to prerender at build time.
 *
 * Without this, /t/[slug] and /b/[id] are partial prerenders: Vercel serves a static shell and a
 * function resumes the render on every request (200-650 ms measured on the live site). Listing the
 * pages people actually open turns them into static ISR pages served whole from the edge, and
 * lets a Radar link prefetch the full page so the click is instant. Unlisted pages still work:
 * they get the shell on first visit and are cached after it.
 *
 * Cache Components needs at least one param per route, so an unconfigured or failing database
 * falls back to one placeholder that renders the "not found" state. A page whose data fails to
 * load at build time is left to request time (components/loaders.tsx), so the build never needs
 * the database.
 */
const TOP_TOPICS = 40;
const RECENT_BREAKOUTS = 30;

export async function topicSlugs(): Promise<{ slug: string }[]> {
  const supa = db();
  if (supa) {
    const { data, error } = await supa.from("topics").select("slug")
      .gte("source_count", 2).gt("heat_score", 0).order("heat_score", { ascending: false }).limit(TOP_TOPICS);
    if (error) console.error("topicSlugs", error.message);
    const slugs = ((data ?? []) as { slug: string }[]).map((t) => ({ slug: t.slug }));
    if (slugs.length) return slugs;
  }
  return [{ slug: "__none__" }];
}

export async function breakoutIds(): Promise<{ id: string }[]> {
  const supa = db();
  if (supa) {
    const since = new Date(Date.now() - 2 * 86400_000).toISOString();
    const { data, error } = await supa.from("breakouts").select("id")
      .gte("detected_at", since).order("breakout_ratio", { ascending: false }).limit(RECENT_BREAKOUTS);
    if (error) console.error("breakoutIds", error.message);
    const ids = ((data ?? []) as { id: number }[]).map((b) => ({ id: String(b.id) }));
    if (ids.length) return ids;
  }
  return [{ id: "0" }];
}
