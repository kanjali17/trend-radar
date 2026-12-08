import { Suspense } from "react";
import { Shell } from "@/components/Shell";
import { PanelSkeleton } from "@/components/Skeletons";
import { TrendLoader } from "@/components/loaders";

export default function Page({ params }: PageProps<"/t/[slug]">) {
  return (
    <Shell>
      <div className="mx-auto max-w-[860px] px-5 py-8">
        <Suspense fallback={<PanelSkeleton />}><TrendLoader params={params} /></Suspense>
      </div>
    </Shell>
  );
}
