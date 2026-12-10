import { Suspense } from "react";
import { Panel } from "@/components/Panel";
import { PanelSkeleton } from "@/components/Skeletons";
import { BreakoutLoader } from "@/components/loaders";

export default function Page({ params }: PageProps<"/b/[id]">) {
  return (
    <Panel>
      <Suspense fallback={<PanelSkeleton />}><BreakoutLoader params={params} inPanel /></Suspense>
    </Panel>
  );
}
