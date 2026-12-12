import { Suspense } from "react";
import { Panel } from "@/components/Panel";
import { PanelSkeleton } from "@/components/Skeletons";
import { TrendLoader } from "@/components/loaders";
import { topicSlugs } from "@/lib/static-params";

/** Prerender the pages people open most; see lib/static-params.ts. */
export const generateStaticParams = topicSlugs;

export default function Page({ params }: PageProps<"/t/[slug]">) {
  return (
    <Panel>
      <Suspense fallback={<PanelSkeleton />}><TrendLoader params={params} inPanel /></Suspense>
    </Panel>
  );
}
