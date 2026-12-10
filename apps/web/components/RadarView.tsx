"use client";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";
import { ActionChip, AffectsYou, HeatBar, Spark, VerdictBadge } from "./ui";
import { BreakoutRail } from "./BreakoutRail";
import { EMPTY, KEYS, useLocal, useNow } from "@/lib/local";
import { matchesQuery, rankTopics, type RankedTopic } from "@/lib/radar";
import { CATEGORIES, type BreakoutCard, type Range, type TopicCard } from "@/lib/types";
import { heatColor } from "@/lib/format";

const PAGE = 10;

type Chip = "All" | "For you" | "Following" | (typeof CATEGORIES)[number];

export function RadarView({ topics, breakouts }: { topics: TopicCard[]; breakouts: BreakoutCard[] }) {
  const params = useSearchParams();
  const range = (params.get("range") as Range) ?? "7d";
  const q = params.get("q") ?? "";
  const [chip, setChip] = useState<Chip>("All");
  const [showFading, setShowFading] = useState(false);
  const [showAll, setShowAll] = useState(false);
  const [interests, , hydrated] = useLocal<string[]>(KEYS.interests, EMPTY);
  const [follows] = useLocal<string[]>(KEYS.follows, EMPTY);
  const clientNow = useNow();
  const now = clientNow ?? (topics[0] ? new Date(topics[0].updated_at).getTime() : 0);

  const ranked = useMemo(() => rankTopics(topics, range, interests, now), [topics, range, interests, now]);
  const filtered = ranked.filter((t) => {
    if (!matchesQuery(t, q)) return false;
    if (chip === "All") return true;
    if (chip === "For you") return t.affects;
    if (chip === "Following") return follows.includes(t.slug);
    return t.category === chip;
  });
  const heroPool = ranked.filter((t) => t.status !== "fading");
  const hero = [...heroPool].sort((a, b) => b.rise - a.rise || b.heat_score - a.heat_score)[0];
  const showHero = !!hero && !q && chip === "All";
  // Rank among active (non-fading) topics, so numbers never skip; fading ones are listed unranked.
  const rankOf = new Map(heroPool.map((t, i) => [t.id, i + 1]));
  // The hero is already on screen, so the list doesn't repeat it.
  const active = filtered.filter((t) => t.status !== "fading" && !(showHero && t.id === hero.id));
  const visible = showAll ? active : active.slice(0, PAGE);
  const fading = filtered.filter((t) => t.status === "fading");

  const chips: Chip[] = ["All", "For you", ...(follows.length ? (["Following"] as Chip[]) : []), ...CATEGORIES];

  return (
    <div className="mx-auto max-w-[1280px] px-4 pb-16 pt-4 md:px-8">
      {showHero && <Hero t={hero} rank={rankOf.get(hero.id) ?? hero.rank} />}
      {breakouts.length > 0 && (
        <div className="mt-4 lg:hidden"><BreakoutRail breakouts={breakouts} horizontal /></div>
      )}
      <div className="no-scrollbar mt-4 flex gap-2 overflow-x-auto">
        {chips.map((c) => (
          <button key={c} onClick={() => setChip(c)}
            className={`h-8 shrink-0 rounded-full border px-4 text-[13px] ${chip === c ? "border-blue bg-blue font-semibold text-white" : "border-line2 bg-card text-grey hover:border-blue/60"}`}>
            {c}
          </button>
        ))}
      </div>
      {q && <p className="mt-3 text-sm text-muted">Results for “{q}” · <Link href="/" className="text-blue">clear</Link></p>}

      <div className="mt-4 flex gap-5">
        <section className="min-w-0 flex-1 lg:max-w-[70%]">
          {active.length === 0 && !showHero ? (
            <Empty chip={chip} hasInterests={interests.length > 0} hydrated={hydrated} q={q} />
          ) : (
            <ol className="flex flex-col gap-2.5">
              {visible.map((t, i) => <TrendRow key={t.id} t={t} i={i} rank={rankOf.get(t.id)} />)}
            </ol>
          )}
          {active.length > PAGE && (
            <button onClick={() => setShowAll((v) => !v)}
              className="mt-3 h-10 w-full rounded-xl border border-line bg-card text-[13px] font-semibold text-grey hover:border-line2 hover:text-ink2">
              {showAll ? "Show fewer" : `Show ${active.length - PAGE} more`}
            </button>
          )}
          {fading.length > 0 && (
            <div className="mt-6">
              <button onClick={() => setShowFading((v) => !v)} className="sec flex items-center gap-2 hover:text-ink2">
                {showFading ? "▾" : "▸"} Fading ({fading.length})
              </button>
              {showFading && <ol className="mt-3 flex flex-col gap-2.5 opacity-70">{fading.map((t, i) => <TrendRow key={t.id} t={t} i={i} />)}</ol>}
            </div>
          )}
        </section>
        <aside className="hidden w-[30%] min-w-[300px] max-w-[340px] lg:block">
          <BreakoutRail breakouts={breakouts} />
        </aside>
      </div>
    </div>
  );
}

function Movement({ m }: { m: RankedTopic["movement"] }) {
  if (m.kind === "new") return <span className="text-[11px] font-bold text-blue">NEW</span>;
  if (m.kind === "up") return <span className="text-[11px] font-bold text-green">▲ {m.n}</span>;
  if (m.kind === "down") return <span className="text-[11px] font-bold text-red">▼ {m.n}</span>;
  return <span className="text-[11px] font-bold text-faint">–</span>;
}

function Hero({ t, rank }: { t: RankedTopic; rank: number }) {
  return (
    <Link href={`/t/${t.slug}`} className="card fade-in relative flex flex-col gap-4 overflow-hidden border-[#2a3760] p-6 md:flex-row md:items-center"
      style={{ background: "linear-gradient(120deg,#131c36,#10172a 60%)" }}>
      <div className="min-w-0 flex-1">
        <div className="text-[11px] font-bold tracking-[.14em] text-orange">● FASTEST RISING <span className="text-faint">· #{rank} BY HEAT</span></div>
        <div className="mt-1.5 flex flex-wrap items-center gap-3 text-2xl font-bold">{t.name}{t.affects && <AffectsYou />}</div>
        <p className="mt-1.5 text-sm text-muted">{t.one_liner}</p>
      </div>
      <div className="hidden md:block"><Spark values={t.window} w={300} h={62} /></div>
      <div className="flex items-center gap-6">
        <div className="text-center">
          <div className="font-mono text-[38px] font-bold leading-none" style={{ color: heatColor(t.heat_score) }}>{Math.round(t.heat_score)}</div>
          <div className="mt-1 text-[11px] tracking-widest text-muted">HEAT</div>
        </div>
        <div className="flex flex-col items-start gap-2"><VerdictBadge v={t.legit} /><ActionChip a={t.action} /></div>
      </div>
    </Link>
  );
}

function TrendRow({ t, i, rank }: { t: RankedTopic; i: number; rank?: number }) {
  return (
    <li className="fade-in group relative" style={{ animationDelay: `${Math.min(i, 12) * 30}ms` }}>
      <Link href={`/t/${t.slug}`} className="card flex items-center gap-4 px-4 py-3 transition-colors hover:border-line2 hover:bg-[#121b33] md:px-5">
        <div className="w-10 shrink-0">
          <div className="font-mono text-lg font-bold">{rank ? `#${rank}` : "–"}</div>
          <Movement m={t.movement} />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[15px] font-semibold leading-snug">
            <span className="min-w-0 break-words md:truncate">{t.name}</span>{t.affects && <AffectsYou />}
          </div>
          <div className="mt-1 line-clamp-2 text-[12.5px] text-muted md:truncate">{t.one_liner}</div>
          <div className="mt-2 flex flex-wrap items-center gap-1.5 md:hidden">
            <VerdictBadge v={t.legit} small />
            <ActionChip a={t.action} />
          </div>
        </div>
        <div className="hidden sm:block"><Spark values={t.window} /></div>
        <HeatBar h={t.heat_score} />
        <div className="hidden w-[100px] flex-col items-start gap-1.5 md:flex">
          <VerdictBadge v={t.legit} small />
          <ActionChip a={t.action} />
        </div>
      </Link>
      {t.topTake && (
        <div className="pointer-events-none absolute left-16 top-full z-20 mt-1 hidden w-[420px] rounded-lg border border-line2 bg-panel p-3 text-xs shadow-xl group-focus-within:block group-hover:block">
          <span className={t.topTake.side === "bull" ? "text-green" : "text-amber"}>{t.topTake.side === "bull" ? "Bullish" : "Skeptical"}</span>
          <span className="text-ink2"> “{t.topTake.text}”</span>
          <span className="text-muted"> · {t.topTake.author}</span>
        </div>
      )}
    </li>
  );
}

function Empty({ chip, hasInterests, hydrated, q }: { chip: Chip; hasInterests: boolean; hydrated: boolean; q: string }) {
  let msg = "Nothing here yet. The radar fills up as the pipeline finds topics on two or more sources.";
  if (q) msg = `No trends match “${q}”.`;
  else if (chip === "For you") msg = hydrated && !hasInterests
    ? "Pick a few interests (⚙ Interests, top right) and matching trends show up here."
    : "No current trends match your interests. Check back after the next update.";
  else if (chip === "Following") msg = "You aren't following any trends that are on the radar right now.";
  else if (chip !== "All") msg = `No ${chip.toLowerCase()} trends on the radar right now.`;
  return <div className="card px-6 py-12 text-center text-sm text-muted">{msg}</div>;
}
