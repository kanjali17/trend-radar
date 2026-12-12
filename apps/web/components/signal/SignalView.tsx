"use client";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { ActionChip, VerdictBadge } from "@/components/ui";
import { MoodBar, MoodShift } from "./MoodBar";
import { VoiceQuote } from "./VoiceQuote";
import { EMPTY, KEYS, useLocal, useNow } from "@/lib/local";
import type { LabPost } from "@/lib/labs";
import { LabsLane } from "./LabsLane";
import { markCaughtUp, minutesSaved, moodShift, overallMood, receiptLines, streak, type SignalRun } from "@/lib/signal";
import type { SignalCard } from "@/lib/signal-data";
import { fmtNum, timeAgo } from "@/lib/format";

const NO_READS: Record<string, string[]> = {};

/** Count a card as read once most of it has been on screen for a moment. */
function useReadOnView(onRead: () => void) {
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    let timer: ReturnType<typeof setTimeout> | null = null;
    const io = new IntersectionObserver(([e]) => {
      if (e.isIntersecting) timer = setTimeout(onRead, 1200);
      else if (timer) clearTimeout(timer);
    }, { threshold: Math.min(0.6, (window.innerHeight * 0.8) / Math.max(1, el.offsetHeight)) });
    io.observe(el);
    return () => { io.disconnect(); if (timer) clearTimeout(timer); };
  }, [onRead]);
  return ref;
}

function Card({ c, i, total, read, onRead }: { c: SignalCard; i: number; total: number; read: boolean; onRead: () => void }) {
  const ref = useReadOnView(onRead);
  const t = c.topic;
  const dropped = Math.max(0, c.seen - c.kept);
  return (
    <article ref={ref} id={`s-${t.slug}`} className={`card fade-in scroll-mt-24 p-4 md:p-5 ${read ? "border-line" : "border-line2"}`}
      style={{ animationDelay: `${Math.min(i, 6) * 60}ms` }}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-xs font-bold text-faint">{i + 1}/{total}</span>
        {t.category && <span className="text-[11px] font-semibold uppercase tracking-wider text-faint">{t.category}</span>}
        <VerdictBadge v={t.legit} small />
        <ActionChip a={t.action} />
        <MoodShift prev={c.prev} cur={c.mood} />
        {read && <span className="ml-auto text-[11px] font-semibold text-green" aria-label="Read">✓ read</span>}
      </div>
      <h2 className="mt-2 text-xl font-bold leading-snug">
        <Link href={`/t/${t.slug}`} className="hover:text-blue">{t.name}</Link>
      </h2>
      {t.one_liner && <p className="mt-1 text-sm text-muted">{t.one_liner}</p>}
      <div className="mt-4"><MoodBar mood={c.mood} /></div>
      <div className="mt-4 grid gap-3 md:grid-cols-2">
        <VoiceQuote post={c.pos} side="pos" />
        <VoiceQuote post={c.neg} side="neg" />
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-muted">
        <span>
          <span className="font-mono text-ink2">{c.kept}</span> credible {c.kept === 1 ? "voice" : "voices"} out of{" "}
          <span className="font-mono">{fmtNum(c.seen)}</span> posts read
          {dropped > 0 && receiptLines(c.receipt)[0] && <> · most dropped: {receiptLines(c.receipt)[0].label}</>}
        </span>
        <Link href={`/t/${t.slug}#voices`} className="ml-auto font-semibold text-[#8fb2ff] hover:text-white">All voices →</Link>
      </div>
    </article>
  );
}

function CaughtUp({ run, readCount, total, streakDays, onReached }: {
  run: SignalRun | null; readCount: number; total: number; streakDays: number; onReached: () => void;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) onReached(); }, { threshold: 0.5 });
    io.observe(el);
    return () => io.disconnect();
  }, [onReached]);
  const lines = receiptLines(run?.receipt ?? {});
  const max = Math.max(1, ...lines.map((l) => l.n));
  const seen = run?.seen ?? 0;
  return (
    <section ref={ref} aria-labelledby="caught-up" className="card mt-6 overflow-hidden">
      <div className="bg-gradient-to-r from-blue/15 via-transparent to-orange/15 px-5 py-6 text-center md:px-8">
        <div aria-hidden className="mx-auto flex size-12 items-center justify-center rounded-full bg-green/15 text-2xl text-green">✓</div>
        <h2 id="caught-up" className="mt-3 text-2xl font-bold">You&apos;re caught up</h2>
        <p className="mt-1 text-sm text-muted">
          {readCount >= total ? "That's everything worth knowing today." : `${readCount} of ${total} read. That's the whole list for today.`}
          {seen > 0 && <> You skipped about <span className="font-semibold text-ink2">{minutesSaved(seen)} minutes</span> of scrolling.</>}
        </p>
        {streakDays > 0 && (
          <p className="mt-3 inline-flex items-center gap-1.5 rounded-full border border-orange/40 bg-orange/12 px-3 py-1 text-sm font-semibold text-orange">
            <span aria-hidden>🔥</span> {streakDays}-day streak
          </p>
        )}
      </div>
      {lines.length > 0 && (
        <div className="border-t border-line px-5 py-5 md:px-8">
          <h3 className="sec">What the filter dropped</h3>
          <p className="mt-1 text-[13px] text-muted">
            We read <span className="font-mono text-ink2">{fmtNum(seen)}</span> posts.{" "}
            <span className="font-mono text-green">{fmtNum(run?.kept ?? 0)}</span> made the cut.
          </p>
          <ul className="mt-3 space-y-2">
            {lines.map((l) => (
              <li key={l.code} className="grid grid-cols-[1fr_auto] items-center gap-x-3 gap-y-1 text-[13px] md:grid-cols-[220px_1fr_auto]">
                <span className="text-ink2">{l.label}</span>
                <span className="col-span-2 row-start-2 h-1.5 overflow-hidden rounded-full bg-line md:col-span-1 md:row-start-auto">
                  <span className="block h-full rounded-full bg-gradient-to-r from-blue to-orange" style={{ width: `${(l.n / max) * 100}%` }} />
                </span>
                <span className="font-mono text-muted">{fmtNum(l.n)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      <p className="border-t border-line px-5 py-3 text-center text-[12px] text-faint">
        The next Signal lands tomorrow morning. <Link href="/" className="text-[#8fb2ff] hover:text-white">Browse the full Radar →</Link>
      </p>
    </section>
  );
}

export function SignalView({ cards, run, labs = [] }: { cards: SignalCard[]; run: SignalRun | null; labs?: LabPost[] }) {
  const now = useNow();
  const runDay = run?.ran_at?.slice(0, 10) ?? "none";
  const [readMap, setReadMap] = useLocal<Record<string, string[]>>(KEYS.signalRead, NO_READS);
  const [days, setDays] = useLocal<string[]>(KEYS.caughtUp, EMPTY);
  const read = useMemo(() => new Set(readMap[runDay] ?? []), [readMap, runDay]);
  const [reached, setReached] = useState(false);

  const markRead = useMemo(() => {
    const fns: Record<string, () => void> = {};
    for (const c of cards) {
      fns[c.topic.slug] = () => setReadMap((prev) => {
        const cur = prev[runDay] ?? [];
        if (cur.includes(c.topic.slug)) return prev;
        return { [runDay]: [...cur, c.topic.slug] };          // keep only the latest run's reads
      });
    }
    return fns;
  }, [cards, runDay, setReadMap]);
  const onReached = useMemo(() => () => setReached(true), []);

  const overall = overallMood(cards.map((c) => ({ mood: c.mood, kept: c.kept })));
  const mover = [...cards]
    .map((c) => ({ c, s: moodShift(c.prev, c.mood) }))
    .filter((x) => x.s && Math.abs(x.s.delta) >= 15)
    .sort((a, b) => Math.abs(b.s!.delta) - Math.abs(a.s!.delta))[0];
  const total = cards.length;
  const readCount = cards.filter((c) => read.has(c.topic.slug)).length;
  const streakDays = now ? streak(days, now) : 0;
  // The day counts toward the streak only once every card was read and the reader got to the end.
  const done = reached && total > 0 && readCount >= total;
  useEffect(() => {
    if (done) setDays((prev) => markCaughtUp(prev, Date.now()));
  }, [done, setDays]);

  if (!total) {
    return (
      <div className="mx-auto max-w-[760px] px-4 py-16 text-center md:px-8">
        <h1 className="text-2xl font-bold">The Signal</h1>
        <p className="mx-auto mt-3 max-w-md text-sm text-muted">
          The first daily read of what credible builders think is on its way. It shows up here after the next Signal run.
        </p>
        <Link href="/" className="mt-6 inline-block text-sm font-semibold text-[#8fb2ff] hover:text-white">Browse the Radar meanwhile →</Link>
        <div className="text-left"><LabsLane posts={labs} /></div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-[860px] px-4 pb-20 pt-6 md:px-8">
      <header className="fade-in">
        <p className="sec">The Signal{run?.ran_at && now ? ` · updated ${timeAgo(run.ran_at, now)}` : ""}</p>
        <h1 className="mt-1 text-[28px] font-bold leading-tight md:text-[34px]">
          What builders actually think, <span className="bg-gradient-to-r from-blue to-orange bg-clip-text text-transparent">minus the noise</span>
        </h1>
        <p className="mt-2 max-w-2xl text-[15px] text-muted">
          We read {run ? <span className="font-mono text-ink2">{fmtNum(run.seen)}</span> : "hundreds of"} posts from tech X and Hacker News,
          dropped the bait and the hype, and kept {run ? <span className="font-mono text-green">{fmtNum(run.kept)}</span> : "the"} credible voices.
          {" "}{total} trends, about {Math.max(2, Math.round(total * 0.4))} minutes.
        </p>
      </header>

      <div className="card fade-in mt-5 p-4 md:p-5">
        <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
          <div className="min-w-[220px] flex-1">
            <p className="text-[11px] font-bold uppercase tracking-wider text-faint">Tech mood today</p>
            <div className="mt-1.5"><MoodBar mood={overall} big /></div>
          </div>
          {mover && (
            <a href={`#s-${mover.c.topic.slug}`} className="rounded-[10px] border border-line2 bg-card2 px-3 py-2 text-[13px] hover:border-blue/60">
              <span className="block text-[11px] font-bold uppercase tracking-wider text-faint">Biggest mood swing</span>
              <span className="font-semibold">{mover.c.topic.name}</span>{" "}
              <span className={`font-mono text-[12px] ${mover.s!.delta > 0 ? "text-green" : "text-red"}`}>
                {mover.s!.delta > 0 ? "▲" : "▼"} {Math.abs(mover.s!.delta)}
              </span>
            </a>
          )}
        </div>
        <div className="mt-4 flex items-center gap-3">
          <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-line" role="progressbar" aria-valuemin={0} aria-valuemax={total}
            aria-valuenow={readCount} aria-label="Trends read today">
            <span className="block h-full rounded-full bg-gradient-to-r from-blue to-orange transition-[width] duration-500"
              style={{ width: `${(readCount / total) * 100}%` }} />
          </div>
          <span className="font-mono text-[12px] text-muted">{readCount}/{total} read</span>
          {streakDays > 0 && <span className="text-[12px] font-semibold text-orange" title="Days in a row you got caught up">🔥 {streakDays}</span>}
        </div>
      </div>

      <LabsLane posts={labs} />

      <div className="mt-5 space-y-4">
        {cards.map((c, i) => (
          <Card key={c.topic.id} c={c} i={i} total={total} read={read.has(c.topic.slug)} onRead={markRead[c.topic.slug]} />
        ))}
      </div>

      <CaughtUp run={run} readCount={readCount} total={total} streakDays={streakDays} onReached={onReached} />
      <p className="mt-4 text-center text-[11px] text-faint">
        Mood is the share of credible posts that are positive, mixed, skeptical or neutral, weighted by credibility. Every post links to the original.
      </p>
    </div>
  );
}
