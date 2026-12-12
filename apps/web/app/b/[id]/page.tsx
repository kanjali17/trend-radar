import { Suspense } from "react";
import Link from "next/link";
import { Shell } from "@/components/Shell";
import { PanelSkeleton } from "@/components/Skeletons";
import { BreakoutLoader } from "@/components/loaders";
import { breakoutIds } from "@/lib/static-params";

/** Prerender the pages people open most; see lib/static-params.ts. */
export const generateStaticParams = breakoutIds;

export default function Page({ params }: PageProps<"/b/[id]">) {
  return (
    <Shell>
      <div className="mx-auto max-w-[860px] px-5 py-8">
        <Link href="/" className="mb-5 inline-block text-[13px] text-muted hover:text-ink2">← Radar</Link>
        <Suspense fallback={<PanelSkeleton />}><BreakoutLoader params={params} /></Suspense>
      </div>
    </Shell>
  );
}
