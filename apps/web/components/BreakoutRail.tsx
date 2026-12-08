import Link from "next/link";
import { VerdictBadge } from "./ui";
import { fmtNum } from "@/lib/format";
import type { BreakoutCard } from "@/lib/types";

const SMALL_ACCOUNT = 10_000;

function initials(name: string | null) {
  return (name ?? "?").replace(/^@/, "").slice(0, 2).toUpperCase();
}

export function BreakoutCardView({ b, wide }: { b: BreakoutCard; wide?: boolean }) {
  const it = b.item;
  const handle = it.author ? `@${it.author.replace(/^@/, "")}` : "";
  const small = (it.author_followers ?? 0) < SMALL_ACCOUNT;
  return (
    <div className={`card fade-in relative flex flex-col gap-2 p-3.5 hover:border-line2 ${wide ? "w-[300px] shrink-0" : ""}`}>
      <Link href={`/b/${b.id}`} className="absolute inset-0" aria-label="Open breakout post" />
      <div className="flex items-center gap-2">
        <span className="inline-flex size-7 items-center justify-center rounded-full bg-orange/20 text-[11px] font-extrabold text-orange">{initials(it.author)}</span>
        <div className="min-w-0 leading-tight">
          <div className="truncate text-[13px] font-bold">{handle}</div>
          <div className="text-[11px] text-muted">{fmtNum(it.author_followers)} followers{small && <span className="font-bold text-amber"> · Small account</span>}</div>
        </div>
        <a href={it.url} target="_blank" rel="noopener noreferrer" className="relative z-10 ml-auto text-[11px] text-[#8fb2ff] hover:underline">Open post ↗</a>
      </div>
      <p className="line-clamp-2 text-[12.5px] leading-snug">{(it.body ?? it.title ?? "").split("\n")[0]}</p>
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] text-muted">♥ {fmtNum(it.likes)} · ↻ {fmtNum(it.reposts)} · {fmtNum(it.views)} views</span>
        <VerdictBadge v={b.verdict ?? "unverified"} small />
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
