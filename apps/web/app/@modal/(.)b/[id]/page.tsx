import { Suspense } from "react";
import { Panel } from "@/components/Panel";
import { PanelSkeleton } from "@/components/Skeletons";
import { BreakoutLoader } from "@/components/loaders";
import { breakoutIds } from "@/lib/static-params";

/** Prerender the pages people open most; see lib/static-params.ts. */
export const generateStaticParams = breakoutIds;

export default function Page({ params }: PageProps<"/b/[id]">) {
  return (
    <Panel>
      <Suspense fallback={<PanelSkeleton />}><BreakoutLoader params={params} inPanel /></Suspense>
    </Panel>
  );
}
