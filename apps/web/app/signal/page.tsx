import { Suspense } from "react";
import type { Metadata } from "next";
import { Shell, NotConfigured } from "@/components/Shell";
import { SignalView } from "@/components/signal/SignalView";
import { getLabs, getSignal } from "@/lib/signal-data";

export const metadata: Metadata = {
  title: "The Signal · Trend Radar",
  description: "What credible builders think about today's tech trends, with the spam, bait and hype filtered out. Three minutes, then you're caught up.",
};

function SignalSkeleton() {
  return (
    <div className="mx-auto max-w-[860px] space-y-4 px-4 pt-6 md:px-8" aria-busy="true" aria-label="Loading the Signal">
      <div className="skeleton h-24" />
      <div className="skeleton h-28" />
      {[0, 1, 2].map((i) => <div key={i} className="skeleton h-72" />)}
    </div>
  );
}

async function Signal() {
  const [data, labs] = await Promise.all([getSignal(), getLabs()]);
  if (!data.configured) return <NotConfigured />;
  if (data.error) {
    return <div className="mx-auto max-w-xl px-6 py-24 text-center text-sm text-muted">Couldn&apos;t reach the database just now. Try again in a minute.</div>;
  }
  return <SignalView cards={data.cards} run={data.run} labs={labs} />;
}

export default function Page() {
  return (
    <Shell>
      <Suspense fallback={<SignalSkeleton />}><Signal /></Suspense>
    </Shell>
  );
}
