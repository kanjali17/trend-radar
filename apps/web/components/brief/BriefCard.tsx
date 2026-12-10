import Link from "next/link";
import { ActionChip, VerdictBadge } from "@/components/ui";
import type { BriefTrend } from "@/lib/brief";

/** Citation chip that opens the source itself, in a new tab. */
function CiteLink({ n, url }: { n: number; url: string }) {
  return (
    <a href={url} target="_blank" rel="noopener noreferrer" aria-label={`Source ${n} (opens in a new tab)`}
      className="ml-1 inline-flex h-[18px] min-w-5 items-center justify-center rounded-[5px] bg-[#1d2c55] px-1.5 align-[2px] text-[11px] font-bold text-[#8fb2ff] hover:bg-[#28407a]">
      {n}
    </a>
  );
}

export function BriefCard({ trend, rank }: { trend: BriefTrend; rank: number }) {
  return (
    <article className="card fade-in p-4 md:p-5">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-xs font-bold text-faint">#{rank}</span>
        <VerdictBadge v={trend.verdict} small />
        <ActionChip a={trend.action} />
        <span className="ml-auto font-mono text-xs text-muted" title="Heat 0–100">Heat {Math.round(trend.heat)}</span>
      </div>
      <h3 className="mt-2 text-lg font-bold leading-snug">
        <Link href={`/t/${trend.slug}`} className="hover:text-blue">{trend.name}</Link>
      </h3>
      {trend.one_liner && <p className="mt-1 text-sm text-muted">{trend.one_liner}</p>}
      <p className="mt-3 text-[15px] leading-7 text-ink2">
        {trend.sentences.map((s, i) => (
          <span key={i}>
            {s.text}
            {s.cites.map((c) => <CiteLink key={c.n} n={c.n} url={c.url} />)}{" "}
          </span>
        ))}
      </p>
      <Link href={`/t/${trend.slug}`} className="mt-3 inline-block text-[13px] font-semibold text-[#8fb2ff] hover:text-white">
        Full breakdown →
      </Link>
    </article>
  );
}
