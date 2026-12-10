"use client";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { ActionChip, AffectsYou, HeatBar, Spark, VerdictBadge } from "./ui";
import { BreakoutRail } from "./BreakoutRail";
import { FollowChangeBadge, useSeen } from "./Follow";
import { Onboarding } from "./Onboarding";
import { EMPTY, KEYS, useLocal, useNow } from "@/lib/local";
import { matchesQuery, parseSort, rankTopics, sortTopics, type RankedTopic, type Sort } from "@/lib/radar";
import {
  baselineFor, diffSince, diffSummary, followChanges, hasChanges, nextVisit, seedSeen, sinceLabel,
  type Change, type FollowChange, type RadarEntry, type VisitState,
} from "@/lib/visits";
import { CATEGORIES, type BreakoutCard, type Range, type TopicCard } from "@/lib/types";
import { heatColor } from "@/lib/format";

const PAGE = 10;

type Chip = "All" | "For you" | "Following" | (typeof CATEGORIES)[number];

export function RadarView({ topics, breakouts }: { topics: TopicCard[]; breakouts: BreakoutCard[] }) {
  const params = useSearchParams();
  const router = useRouter();
  const path = usePathname();
  const range = (params.get("range") as Range) ?? "7d";
  const q = params.get("q") ?? "";
  const sort = parseSort(params.get("sort"));
  const [chip, setChip] = useState<Chip>("All");
  const [showFading, setShowFading] = useState(false);
  const [showAll, setShowAll] = useState(false);
  const [interests, , hydrated] = useLocal<string[]>(KEYS.interests, EMPTY);
  const [follows] = useLocal<string[]>(KEYS.follows, EMPTY);
  const [visit, setVisit] = useLocal<VisitState | null>(KEYS.visit, null);
  const [seen, setSeen] = useSeen();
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
  const active = sortTopics(filtered.filter((t) => t.status !== "fading" && !(showHero && t.id === hero.id)), sort);
  const visible = showAll ? active : active.slice(0, PAGE);
  const fading = sort === "top" ? filtered.filter((t) => t.status === "fading") : [];

  // What the radar looks like now, for "Since your last visit" and follow badges (rank by heat, fading unranked).
  const entries: RadarEntry[] = useMemo(
    () => ranked.map((t) => ({ slug: t.slug, heat_score: t.heat_score, legit: t.legit, rank: rankOf.get(t.id) ?? null })),
    // rankOf is derived from ranked
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [ranked],
  );
  // Client-only (clientNow is null on the server), so the strip never causes a hydration mismatch.
  const diff = useMemo(() => {
    const base = clientNow != null && entries.length ? baselineFor(visit, clientNow) : null;
    return base ? diffSince(base, entries) : null;
  }, [visit, entries, clientNow]);
  const changes = hasChanges(diff) ? diff.changes : NO_CHANGES;
  const followed = useMemo(() => followChanges(follows, seen, entries), [follows, seen, entries]);
  const followedChanged = Object.keys(followed).length;

  // Record this view once per mount. nextVisit keeps the same baseline that `diff` used above.
  const recorded = useRef(false);
  useEffect(() => {
    if (!hydrated || recorded.current || !entries.length) return;
    recorded.current = true;
    setVisit((prev) => nextVisit(prev, entries, Date.now()));
  }, [hydrated, entries, setVisit]);
  // Followed topics without a "last seen" record start from today's values (no badge).
  useEffect(() => {
    if (!hydrated || !follows.length) return;
    setSeen((prev) => seedSeen(follows, prev, entries, Date.now()) ?? prev);
  }, [hydrated, follows, entries, setSeen]);

  function setSort(next: Sort) {
    const sp = new URLSearchParams(params.toString());
    if (next === "rising") sp.set("sort", "rising");
    else sp.delete("sort");
    const qs = sp.toString();
    router.replace(qs ? `${path}?${qs}` : path, { scroll: false });
  }

  const chips: Chip[] = ["All", "For you", ...(follows.length ? (["Following"] as Chip[]) : []), ...CATEGORIES];

  return (
    <div className="mx-auto max-w-[1280px] px-4 pb-16 pt-4 md:px-8">
      <Onboarding />
      {showHero && <Hero t={hero} rank={rankOf.get(hero.id) ?? hero.rank} change={changes[hero.slug]} follow={followed[hero.slug]} />}
      {breakouts.length > 0 && (
        <div className="mt-4 lg:hidden"><BreakoutRail breakouts={breakouts} horizontal /></div>
      )}
      <div className="mt-4 flex items-center gap-3">
        <div className="no-scrollbar flex min-w-0 flex-1 gap-2 overflow-x-auto p-0.5">
          {chips.map((c) => (
            <button key={c} onClick={() => setChip(c)} aria-pressed={chip === c}
              aria-label={c === "Following" && followedChanged ? `Following, ${followedChanged} changed since you last looked` : undefined}
              className={`inline-flex h-8 shrink-0 items-center gap-1.5 rounded-full border px-4 text-[13px] ${chip === c ? "border-blue bg-blue font-semibold text-white" : "border-line2 bg-card text-grey hover:border-blue/60"}`}>
              {c}
              {c === "Following" && followedChanged > 0 && (
                <span aria-hidden className={`rounded-full px-1.5 font-mono text-[11px] font-bold ${chip === c ? "bg-white/25 text-white" : "bg-blue/20 text-blue"}`}>{followedChanged}</span>
              )}
            </button>
          ))}
        </div>
        <SortToggle sort={sort} onChange={setSort} />
      </div>
      {q && <p className="mt-3 text-sm text-muted">Results for “{q}” · <Link href="/" className="text-blue">clear</Link></p>}
      {hasChanges(diff) && (
        <SinceStrip label={sinceLabel(diff.since, clientNow ?? diff.since)} summary={diffSummary(diff)}
          onDismiss={() => setVisit((prev) => (prev ? { ...prev, baseline: null } : prev))} />
      )}

      <div className="mt-4 flex gap-5">
        <section className="min-w-0 flex-1 lg:max-w-[70%]">
          {active.length === 0 && (!showHero || sort === "rising") ? (
            <Empty chip={chip} hasInterests={interests.length > 0} hydrated={hydrated} q={q} sort={sort} />
          ) : (
            <ol className="flex flex-col gap-2.5" aria-label={sort === "rising" ? "Rising trends, fastest first" : "Top trends by heat"}>
              {visible.map((t, i) => (
                <TrendRow key={t.id} t={t} i={i} rank={rankOf.get(t.id)} sort={sort} change={changes[t.slug]} follow={followed[t.slug]} />
              ))}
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
              {showFading && <ol className="mt-3 flex flex-col gap-2.5 opacity-70">{fading.map((t, i) => <TrendRow key={t.id} t={t} i={i} sort={sort} change={changes[t.slug]} follow={followed[t.slug]} />)}</ol>}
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

function Hero({ t, rank, change, follow }: { t: RankedTopic; rank: number; change?: Change[]; follow?: FollowChange }) {
  return (
    <Link href={`/t/${t.slug}`} className="card fade-in relative flex flex-col gap-4 overflow-hidden border-[#2a3760] p-6 md:flex-row md:items-center"
      style={{ background: "linear-gradient(120deg,#131c36,#10172a 60%)" }}>
      <div className="min-w-0 flex-1">
        <div className="text-[11px] font-bold tracking-[.14em] text-orange">● FASTEST RISING <span className="text-faint">· #{rank} BY HEAT</span></div>
        <div className="mt-1.5 flex flex-wrap items-center gap-3 text-2xl font-bold">
          {t.name}{change && <ChangeDot c={change} />}{t.affects && <AffectsYou />}{follow && <FollowChangeBadge c={follow} />}
        </div>
        <p className="mt-1.5 text-sm text-muted">{t.one_liner}</p>
      </div>
      <div className="hidden md:block"><Spark values={t.window} w={300} h={62} /></div>
      <div className="flex items-center gap-6">
        <div className="text-center" data-tour="heat">
          <div className="font-mono text-[38px] font-bold leading-none" style={{ color: heatColor(t.heat_score) }}>{Math.round(t.heat_score)}</div>
          <div className="mt-1 text-[11px] tracking-widest text-muted">HEAT</div>
        </div>
        <div className="flex flex-col items-start gap-2">
          <span data-tour="verdict" className="inline-flex"><VerdictBadge v={t.legit} /></span>
          <span data-tour="action" className="inline-flex"><ActionChip a={t.action} /></span>
        </div>
      </div>
    </Link>
  );
}

function TrendRow({ t, i, rank, sort, change, follow }: {
  t: RankedTopic; i: number; rank?: number; sort: Sort; change?: Change[]; follow?: FollowChange;
}) {
  return (
    <li className="fade-in group relative" style={{ animationDelay: `${Math.min(i, 12) * 30}ms` }}>
      <Link href={`/t/${t.slug}`} className="card flex items-center gap-4 px-4 py-3 transition-colors hover:border-line2 hover:bg-[#121b33] md:px-5">
        {sort === "rising" ? (
          <div className="w-10 shrink-0" title="Heat gained since the previous update">
            <div className="font-mono text-lg font-bold text-green">+{Math.round(t.velocity)}</div>
            <div className="font-mono text-[11px] text-faint">{rank ? `#${rank}` : "–"}</div>
          </div>
        ) : (
          <div className="w-10 shrink-0">
            <div className="font-mono text-lg font-bold">{rank ? `#${rank}` : "–"}</div>
            <Movement m={t.movement} />
          </div>
        )}
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[15px] font-semibold leading-snug">
            <span className="min-w-0 break-words md:truncate">{t.name}</span>
            {change && <ChangeDot c={change} />}{t.affects && <AffectsYou />}{follow && <FollowChangeBadge c={follow} />}
          </div>
          <div className="mt-1 line-clamp-2 text-[12.5px] text-muted md:truncate">{t.one_liner}</div>
          <div className="mt-2 flex flex-wrap items-center gap-1.5 md:hidden">
            <span data-tour="verdict" className="inline-flex"><VerdictBadge v={t.legit} small /></span>
            <span data-tour="action" className="inline-flex"><ActionChip a={t.action} /></span>
          </div>
        </div>
        <div className="hidden sm:block"><Spark values={t.window} /></div>
        <div data-tour="heat"><HeatBar h={t.heat_score} /></div>
        <div className="hidden w-[100px] flex-col items-start gap-1.5 md:flex">
          <span data-tour="verdict" className="inline-flex"><VerdictBadge v={t.legit} small /></span>
          <span data-tour="action" className="inline-flex"><ActionChip a={t.action} /></span>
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

function Empty({ chip, hasInterests, hydrated, q, sort }: { chip: Chip; hasInterests: boolean; hydrated: boolean; q: string; sort: Sort }) {
  let msg = "Nothing here yet. The radar fills up as the pipeline finds topics on two or more sources.";
  if (q) msg = `No trends match “${q}”.`;
  else if (sort === "rising") msg = "Nothing else is gaining heat right now. Switch to Top to see the hottest trends.";
  else if (chip === "For you") msg = hydrated && !hasInterests
    ? "Pick a few interests (⚙ Interests, top right) and matching trends show up here."
    : "No current trends match your interests. Check back after the next update.";
  else if (chip === "Following") msg = "You aren't following any trends that are on the radar right now.";
  else if (chip !== "All") msg = `No ${chip.toLowerCase()} trends on the radar right now.`;
  return <div className="card px-6 py-12 text-center text-sm text-muted">{msg}</div>;
}

const NO_CHANGES: Record<string, Change[]> = {};

function changeText(cs: Change[]): string {
  return cs.map((c) => (c.kind === "new" ? "New" : c.kind === "up" ? `Moved up ${c.n}` : `Verdict changed from ${c.from.replace("_", " ")} to ${c.to.replace("_", " ")}`))
    .join(", ") + " since your last visit";
}

/** Small blue dot on rows that changed since the last visit. */
function ChangeDot({ c }: { c: Change[] }) {
  const text = changeText(c);
  return (
    <span title={text} className="inline-flex size-2 shrink-0 rounded-full bg-blue shadow-[0_0_0_3px_rgba(79,140,255,.18)]">
      <span className="sr-only">{text}</span>
    </span>
  );
}

function SinceStrip({ label, summary, onDismiss }: { label: string; summary: string; onDismiss: () => void }) {
  return (
    <div role="status" className="fade-in mt-3 flex items-center gap-3 rounded-xl border border-blue/35 bg-blue/[.07] py-2 pl-4 pr-2 text-[13px]">
      <span aria-hidden className="size-2 shrink-0 rounded-full bg-blue" />
      <p className="min-w-0 flex-1 text-ink2"><span className="font-semibold text-white">Since {label}:</span> {summary}</p>
      <button onClick={onDismiss} aria-label="Dismiss changes since your last visit"
        className="flex size-8 shrink-0 items-center justify-center rounded-lg text-muted hover:bg-white/5 hover:text-ink">✕</button>
    </div>
  );
}

function SortToggle({ sort, onChange }: { sort: Sort; onChange: (s: Sort) => void }) {
  const opts: [Sort, string, string][] = [
    ["top", "Top", "Hottest trends by heat"],
    ["rising", "Rising", "Trends gaining heat fastest since the last update"],
  ];
  return (
    <div className="flex shrink-0 rounded-lg border border-[#1f2a47] bg-card2 p-[3px] text-xs" role="group" aria-label="Sort trends">
      {opts.map(([v, label, title]) => (
        <button key={v} onClick={() => onChange(v)} aria-pressed={sort === v} title={title}
          className={`h-[26px] rounded-md px-2.5 ${sort === v ? "bg-line2 font-semibold text-white" : "text-muted hover:text-ink2"}`}>{label}</button>
      ))}
    </div>
  );
}
