import { Suspense } from "react";
import Link from "next/link";
import { Shell, NotConfigured } from "@/components/Shell";
import { getScorecard, type Review } from "@/lib/data";
import { fmtDate } from "@/lib/format";

const OUT: Record<Review["outcome_now"], [string, string]> = {
  stuck: ["Stuck", "text-green"], faded: ["Faded", "text-red"], too_early: ["Still too early", "text-grey"],
  held: ["Held up", "text-green"], overstated: ["Overstated", "text-amber"],
};
const VERDICT_LABEL: Record<string, string> = {
  verified: "Verified", mixed: "Mixed", mostly_hype: "Mostly hype", too_early: "Too early",
  checks_out: "Checks out", overstated: "Overstated", unverified: "Unverified", false: "False",
};

function heldUp(r: Review): boolean | null {
  const v = r.verdict_then;
  if (!v || v === "too_early" || r.outcome_now === "too_early") return null;
  if (r.breakout) return r.outcome_now === "held";
  if (v === "verified") return r.outcome_now === "stuck";
  if (v === "mostly_hype") return r.outcome_now === "faded";
  return null;      // "mixed" makes no prediction to check
}

async function Scorecard() {
  const { configured, reviews, firstRun } = await getScorecard();
  if (!configured) return <NotConfigured />;
  const topics = reviews.filter((r) => r.topic);
  const claims = reviews.filter((r) => r.breakout);
  const judged = reviews.map(heldUp).filter((x) => x !== null);
  const held = judged.filter(Boolean).length;
  const count = (o: Review["outcome_now"]) => (topics.length ? topics.filter((r) => r.outcome_now === o).length : "—");
  const tiles = [
    ["Stuck", count("stuck"), "text-green"],
    ["Faded", count("faded"), "text-red"],
    ["Still too early", count("too_early"), "text-grey"],
    ["Verdicts held up", judged.length ? `${held}/${judged.length}` : "—", "text-blue"],
  ] as const;
  const readyOn = firstRun ? new Date(new Date(firstRun).getTime() + 30 * 86400_000) : null;

  return (
    <div className="mx-auto max-w-[1100px] px-4 py-8 md:px-8">
      <h1 className="text-2xl font-bold">Hype scorecard</h1>
      <p className="mt-1 text-sm text-muted">Every week we revisit trends from 30 days ago. Did they stick, fade, or is it still too early? And did our original verdict hold up?</p>
      <div className="mt-6 grid grid-cols-2 gap-3 md:grid-cols-4">
        {tiles.map(([label, val, cls]) => (
          <div key={label} className="card p-4">
            <div className={`font-mono text-3xl font-bold ${cls}`}>{val}</div>
            <div className="mt-1 text-xs text-muted">{label}</div>
          </div>
        ))}
      </div>
      {reviews.length === 0 ? (
        <div className="card mt-6 px-6 py-12 text-center text-sm text-muted">
          The first scorecard needs 30 days of history.{readyOn && <> Verdicts are being logged now; the first review lands around <b className="text-ink2">{fmtDate(readyOn.toISOString())}</b>.</>}
        </div>
      ) : (
        <>
          <Table title="Trends from a month ago" rows={topics} />
          {claims.length > 0 && <Table title="Last month's breakout claims" rows={claims} />}
        </>
      )}
    </div>
  );
}

function Table({ title, rows }: { title: string; rows: Review[] }) {
  return (
    <section className="mt-8">
      <h2 className="sec mb-3">{title}</h2>
      <div className="card overflow-x-auto">
        <table className="w-full min-w-[640px] text-left text-[13px]">
          <thead className="text-[11px] uppercase tracking-wider text-faint">
            <tr><th className="p-3">Trend</th><th className="p-3">Verdict then</th><th className="p-3">Outcome now</th><th className="p-3">Evidence</th></tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} className="border-t border-line">
                <td className="p-3 font-semibold">
                  {r.topic ? <Link href={`/t/${r.topic.slug}`} className="hover:text-blue">{r.topic.name}</Link>
                    : <Link href={`/b/${r.breakout!.id}`} className="hover:text-blue">{r.breakout!.claim_summary ?? "Breakout post"}</Link>}
                </td>
                <td className="p-3 text-ink2">{VERDICT_LABEL[r.verdict_then ?? ""] ?? "–"}</td>
                <td className={`p-3 font-semibold ${OUT[r.outcome_now][1]}`}>{OUT[r.outcome_now][0]}</td>
                <td className="p-3 text-muted">
                  {r.evidence}{r.evidence_url && <a href={r.evidence_url} target="_blank" rel="noopener noreferrer" className="ml-1 text-[#8fb2ff]">↗</a>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export default function Page() {
  return (
    <Shell>
      <Suspense fallback={<div className="mx-auto max-w-[1100px] p-8"><div className="skeleton h-40" /></div>}><Scorecard /></Suspense>
    </Shell>
  );
}
