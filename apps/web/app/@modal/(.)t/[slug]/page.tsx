import { Suspense } from "react";
import { Panel } from "@/components/Panel";
import { PanelSkeleton } from "@/components/Skeletons";
import { TrendLoader } from "@/components/loaders";

export default function Page({ params }: PageProps<"/t/[slug]">) {
  return (
    <Panel>
      <Suspense fallback={<PanelSkeleton />}><TrendLoader params={params} inPanel /></Suspense>
    </Panel>
  );
}
