import Link from "next/link";
import { VerdictBadge } from "./ui";
import type { BreakoutCard } from "@/lib/types";
import { audienceLine, engagementLine, handleOf, postText, siteName } from "@/lib/posts";
import { breakoutBadge } from "@/lib/question";

function initials(name: string | null) {
  return (name ?? "?").replace(/^@/, "").slice(0, 2).toUpperCase();
}

export function BreakoutCardView({ b, wide }: { b: BreakoutCard; wide?: boolean }) {
  const it = b.item;
  const handle = handleOf(it);
  const aud = audienceLine(it);
  return (
    <div className={`card fade-in relative flex flex-col gap-2 p-3.5 hover:border-line2 ${wide ? "w-[300px] shrink-0" : ""}`}>
      <Link href={`/b/${b.id}`} className="absolute inset-0" aria-label="Open breakout post" />
      <div className="flex items-center gap-2">
        <span className="inline-flex size-7 items-center justify-center rounded-full bg-orange/20 text-[11px] font-extrabold text-orange">{initials(it.author)}</span>
        <div className="min-w-0 leading-tight">
          <div className="truncate text-[13px] font-bold">{handle}</div>
          <div className="text-[11px] text-muted">{aud.text}{aud.small && <span className="font-bold text-amber"> · {aud.tag}</span>}</div>
        </div>
        <a href={it.url} target="_blank" rel="noopener noreferrer" className="relative z-10 ml-auto shrink-0 self-start whitespace-nowrap text-[11px] text-blue hover:underline">Open on {siteName(it)} ↗</a>
      </div>
      <p className="line-clamp-2 text-[12.5px] leading-snug">{postText(it)}</p>
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] text-muted">{engagementLine(it)}</span>
        <VerdictBadge v={breakoutBadge(b.verdict ?? "unverified", it)} small />
      </div>
      <div className="text-[11.5px] font-bold text-orange">{Math.round(b.breakout_ratio)}x their usual reach</div>
    </div>
  );
}

export function BreakoutRail({ breakouts, horizontal }: { breakouts: BreakoutCard[]; horizontal?: boolean }) {
  return (
    <div>
      <div className="sec mb-2.5 flex justify-between"><span>⚡ Breakout posts</span><span className="tracking-wide">24h</span></div>
      {breakouts.length === 0 ? (
        <div className="card p-4 text-[12.5px] text-muted">No breakout posts in the last 24 hours.</div>
      ) : horizontal ? (
        <div className="no-scrollbar -mx-4 flex snap-x gap-3 overflow-x-auto px-4">{breakouts.map((b) => <BreakoutCardView key={b.id} b={b} wide />)}</div>
      ) : (
        <div className="flex flex-col gap-2.5">{breakouts.map((b) => <BreakoutCardView key={b.id} b={b} />)}</div>
      )}
    </div>
  );
}
