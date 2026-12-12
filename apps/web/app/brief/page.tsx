import { Suspense } from "react";
import type { Metadata } from "next";
import { Shell, NotConfigured } from "@/components/Shell";
import { BriefCard } from "@/components/brief/BriefCard";
import { getBrief } from "@/lib/brief-data";
import { groupByCategory, siteOrigin } from "@/lib/brief";
import { fmtDate } from "@/lib/format";
import { CATEGORIES } from "@/lib/types";

const BRIEF_SIZE = 5;

export const metadata: Metadata = {
  title: "Daily brief · Trend Radar",
  description: "The five most important AI and tech stories today, each with cited sentences, a verdict and one action.",
  alternates: { types: { "application/rss+xml": `${siteOrigin(process.env.NEXT_PUBLIC_SITE_URL)}/feed.xml` } },
};

function Message({ children }: { children: React.ReactNode }) {
  return <div className="card mt-6 px-6 py-12 text-center text-sm text-muted">{children}</div>;
}

async function Brief() {
  const data = await getBrief();
  if (!data.configured) return <NotConfigured />;
  const trends = data.trends.slice(0, BRIEF_SIZE);
  // Rank follows importance across the whole brief, not within a category.
  const rank = new Map(trends.map((t, i) => [t.slug, i + 1]));
  return (
    <div className="mx-auto max-w-[760px] px-4 py-8 md:px-8">
      <h1 className="text-2xl font-bold">Daily brief</h1>
      <p className="mt-1 text-sm text-muted">
        {fmtDate(data.generatedAt)} · ~3 min read ·{" "}
        <a href="/feed.xml" className="text-[#8fb2ff] hover:text-white">RSS</a>
      </p>
      {data.error ? (
        <Message>Couldn&apos;t reach the database just now. Try again in a minute.</Message>
      ) : trends.length === 0 ? (
        <Message>No brief yet. Trends show up here once they have explainers with cited sources.</Message>
      ) : (
        groupByCategory(trends, CATEGORIES).map((g) => (
          <section key={g.category} className="mt-8">
            <h2 className="sec mb-3">{g.category}</h2>
            <div className="flex flex-col gap-3">
              {g.trends.map((t) => <BriefCard key={t.slug} trend={t} rank={rank.get(t.slug)!} />)}
            </div>
          </section>
        ))
      )}
    </div>
  );
}

export default function Page() {
  return (
    <Shell>
      <Suspense fallback={<div className="mx-auto max-w-[760px] p-8"><div className="skeleton h-40" /></div>}><Brief /></Suspense>
    </Shell>
  );
}
