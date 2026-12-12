import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { TrendDetail } from "./TrendDetail";
import { BreakoutDetailView } from "./BreakoutDetail";
import { getBreakout, getTopic } from "@/lib/data";

/** Inside the side panel, notFound() would replace the whole app; show the message in the panel instead. */
function Missing() {
  return (
    <div className="py-16 text-center">
      <h1 className="text-xl font-bold">Not on the radar</h1>
      <p className="mt-2 text-sm text-muted">This trend or post doesn&apos;t exist, or it hasn&apos;t picked up a second source yet.</p>
      <Link href="/" className="mt-4 inline-block text-sm text-blue">Back to the radar →</Link>
    </div>
  );
}

/**
 * Load at build time if the database answers; otherwise leave the page to request time.
 * A prerendered page (lib/static-params.ts) must never fail the deploy: on an error, connection()
 * postpones this boundary during the build, so the page is served as before (shell, then content).
 * At request time connection() resolves at once and the error is thrown as it always was.
 */
async function loadOrDefer<T>(load: () => Promise<T>): Promise<T> {
  try {
    return await load();
  } catch (err) {
    await connection();
    throw err;
  }
}

export async function TrendLoader({ params, inPanel }: { params: Promise<{ slug: string }>; inPanel?: boolean }) {
  const { slug } = await params;
  const d = await loadOrDefer(() => getTopic(decodeURIComponent(slug)));
  if (!d) {
    if (inPanel) return <Missing />;
    notFound();
  }
  return <TrendDetail d={d} />;
}

export async function BreakoutLoader({ params, inPanel }: { params: Promise<{ id: string }>; inPanel?: boolean }) {
  const { id } = await params;
  const n = Number(id);
  const d = Number.isInteger(n) ? await loadOrDefer(() => getBreakout(n)) : null;
  if (!d) {
    if (inPanel) return <Missing />;
    notFound();
  }
  return <BreakoutDetailView d={d} />;
}
