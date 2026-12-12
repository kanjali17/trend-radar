import { getBrief } from "@/lib/brief-data";
import { buildFeedItems, parseCategory, renderFeed, siteOrigin } from "@/lib/brief";
import { CATEGORIES } from "@/lib/types";

const FEED_SIZE = 10;
const CACHE = "public, max-age=300, s-maxage=600, stale-while-revalidate=1800";

export async function GET(request: Request) {
  const url = new URL(request.url);
  const raw = url.searchParams.get("category");
  const category = parseCategory(raw, CATEGORIES);
  if (raw && !category) {
    return new Response(`Unknown category. Use one of: ${CATEGORIES.join(", ")}.\n`, {
      status: 400,
      headers: { "content-type": "text/plain; charset=utf-8" },
    });
  }
  const origin = siteOrigin(process.env.NEXT_PUBLIC_SITE_URL);
  const brief = await getBrief();
  const trends = brief.trends.filter((t) => !category || t.category === category).slice(0, FEED_SIZE);
  const xml = renderFeed({
    title: category ? `Trend Radar · ${category}` : "Trend Radar · Daily brief",
    link: `${origin}/brief`,
    selfLink: `${origin}/feed.xml${category ? `?category=${category}` : ""}`,
    description: "What matters in AI and tech today, with every claim linked to its source.",
    items: buildFeedItems(trends, origin),
    buildDate: new Date(brief.generatedAt),
  });
  return new Response(xml, {
    headers: {
      "content-type": "application/rss+xml; charset=utf-8",
      // A database outage returns a valid empty feed; don't let CDNs keep it for long.
      "cache-control": brief.error ? "public, max-age=0, s-maxage=30" : CACHE,
    },
  });
}
