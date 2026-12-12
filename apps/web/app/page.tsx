import { Suspense } from "react";
import { Shell, NotConfigured } from "@/components/Shell";
import { RadarView } from "@/components/RadarView";
import { RadarSkeleton } from "@/components/Skeletons";
import { getRadar } from "@/lib/data";
import { SignalBanner } from "@/components/signal/SignalBanner";

async function Radar() {
  const data = await getRadar();
  if (!data.configured) return <NotConfigured />;
  if (data.error) {
    return <div className="mx-auto max-w-xl px-6 py-24 text-center text-sm text-muted">Couldn&apos;t reach the database just now. Try again in a minute.</div>;
  }
  return <RadarView signal={<Suspense fallback={null}><SignalBanner /></Suspense>} topics={data.topics} breakouts={data.breakouts} />;
}

export default function Page() {
  return (
    <Shell>
      <Suspense fallback={<RadarSkeleton />}><Radar /></Suspense>
    </Shell>
  );
}
