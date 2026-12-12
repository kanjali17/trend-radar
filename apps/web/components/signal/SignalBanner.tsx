import Link from "next/link";
import { MoodBar } from "./MoodBar";
import { overallMood } from "@/lib/signal";
import { getSignal } from "@/lib/signal-data";
import { fmtNum } from "@/lib/format";

/** Radar home: today's Signal in one line, the way into the finite daily read. Renders nothing without data. */
export async function SignalBanner() {
  const data = await getSignal();
  if (!data.configured || data.error || !data.cards.length || !data.run) return null;
  const mood = overallMood(data.cards.map((c) => ({ mood: c.mood, kept: c.kept })));
  const n = data.cards.length;
  return (
    <div className="mx-auto max-w-[1280px] px-4 pt-4 md:px-8">
      <Link href="/signal"
        className="card fade-in group flex flex-wrap items-center gap-x-6 gap-y-3 border-blue/30 bg-gradient-to-r from-blue/10 via-card to-orange/10 p-4 hover:border-blue/60">
        <div className="min-w-[200px]">
          <p className="text-[11px] font-bold uppercase tracking-wider text-[#8fb2ff]">Today&apos;s Signal</p>
          <p className="mt-0.5 text-[15px] font-semibold">
            What builders think about {n} {n === 1 ? "trend" : "trends"}, minus the noise
          </p>
          <p className="text-[12px] text-muted">
            {fmtNum(data.run.seen)} posts read, {fmtNum(data.run.kept)} credible voices kept · about {Math.max(2, Math.round(n * 0.4))} min
          </p>
        </div>
        <div className="min-w-[200px] flex-1"><MoodBar mood={mood} /></div>
        <span className="ml-auto whitespace-nowrap rounded-lg bg-blue px-3.5 py-2 text-[13px] font-semibold text-white group-hover:bg-blue/90">
          Read the Signal →
        </span>
      </Link>
    </div>
  );
}
