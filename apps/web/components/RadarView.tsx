"use client";
import {
  PersonalBrief,
  Save,
  recallKey,
  stackKey,
  savedKey,
} from "./PersonalBrief";
import { personalize } from "@/lib/personal";
import { StudyDeck } from "./StudyDeck";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { hostOf } from "@/lib/format";
import { ActionChip, AffectsYou, VerdictBadge } from "./ui";
import { BreakoutRail } from "./BreakoutRail";
import { FollowButton, FollowChangeBadge, useSeen } from "./Follow";
import { Onboarding } from "./Onboarding";
import { EMPTY, KEYS, useLocal, useNow } from "@/lib/local";
import { matchesQuery, rankTopics, type RankedTopic } from "@/lib/radar";
import {
  baselineFor,
  diffSince,
  diffSummary,
  followChanges,
  hasChanges,
  nextVisit,
  seedSeen,
  sinceLabel,
  type Change,
  type FollowChange,
  type RadarEntry,
  type VisitState,
} from "@/lib/visits";
import { CATEGORIES, type BreakoutCard, type TopicCard } from "@/lib/types";

const PAGE = 10;

type Chip =
  | "All"
  | "For you"
  | "Following"
  | "Saved"
  | "Changes"
  | (typeof CATEGORIES)[number];

export function RadarView({
  topics,
  breakouts,
  signal,
}: {
  signal: React.ReactNode;
  topics: TopicCard[];
  breakouts: BreakoutCard[];
}) {
  const params = useSearchParams();
  const q = params.get("q") ?? "";
  const [chip, setChip] = useState<Chip>("All");
  const [showAll, setShowAll] = useState(false);
  const [interests, , hydrated] = useLocal<string[]>(KEYS.interests, EMPTY);
  const [follows] = useLocal<string[]>(KEYS.follows, EMPTY);
  const [companies] = useLocal<string[]>(KEYS.companies, EMPTY);
  const [stack] = useLocal<string[]>(stackKey, EMPTY);
  const [recall] = useLocal<string[]>(recallKey, EMPTY);
  const [saved] = useLocal<string[]>(savedKey, EMPTY);
  const [visit, setVisit] = useLocal<VisitState | null>(KEYS.visit, null);
  const [seen, setSeen] = useSeen();
  const clientNow = useNow();
  const now =
    clientNow ?? (topics[0] ? new Date(topics[0].updated_at).getTime() : 0);

  const ranked = useMemo(
    () => rankTopics(topics, interests, now),
    [topics, interests, now],
  );
  // What the radar looks like now, for "Since your last visit" and follow badges.
  const entries: RadarEntry[] = useMemo(
    () =>
      ranked.map((t) => ({
        slug: t.slug,
        heat_score: t.importance,
        legit: t.legit,
        rank: t.rank,
      })),
    [ranked],
  );
  // Client-only (clientNow is null on the server), so the strip never causes a hydration mismatch.
  const diff = useMemo(() => {
    const base =
      clientNow != null && entries.length
        ? baselineFor(visit, clientNow)
        : null;
    return base ? diffSince(base, entries) : null;
  }, [visit, entries, clientNow]);
  const changes = hasChanges(diff) ? diff.changes : NO_CHANGES;
  const followed = useMemo(
    () => followChanges(follows, seen, entries),
    [follows, seen, entries],
  );
  const followedChanged = Object.keys(followed).length;

  const personal = personalize(
    ranked,
    [...interests, ...companies, ...stack],
    recall,
    follows,
    saved,
    Object.keys(changes),
  );
  const reasons = new Map(personal.map((x) => [x.t.slug, x.explanation]));
  const shortlist = personal
    .filter((x) => x.t.id !== ranked[0]?.id)
    .slice(0, 3);
  const filtered = (
    chip === "For you" ? personal.map((x) => x.t) : ranked
  ).filter((t) => {
    if (!matchesQuery(t, q)) return false;
    if (chip === "All") return true;
    if (chip === "For you") return true;
    if (chip === "Saved") return saved.includes(t.slug);
    if (chip === "Changes") return !!changes[t.slug];
    if (chip === "Following") return follows.includes(t.slug);
    return t.category === chip;
  });
  // The top story leads; the list doesn't repeat it.
  const hero = ranked[0];
  const lessons = [...new Set([...personal.map((x) => x.t), ...ranked])]
    .filter((t) => t.lesson)
    .slice(0, 3);
  const showHero = !!hero && !q && chip === "All";
  const active = filtered.filter(
    (t) =>
      !(
        showHero &&
        (t.id === hero.id || shortlist.some((x) => x.t.id === t.id))
      ),
  );
  const visible = showAll ? active : active.slice(0, PAGE);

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

  const chips: Chip[] = [
    "All",
    "For you",
    "Following",
    "Saved",
    "Changes",
    ...CATEGORIES,
  ];

  return (
    <div className="edition pb-16">
      {chip === "For you" && (
        <div className="mt-4">
          <Onboarding />
          <PersonalBrief topics={ranked} />
        </div>
      )}
      {showHero && (
        <Hero
          t={hero}
          reason={reasons.get(hero.slug)}
          change={changes[hero.slug]}
          follow={followed[hero.slug]}
        />
      )}
      {showHero && shortlist.length > 0 && (
        <section className="personal" aria-label="Your morning brief">
          <div className="flex justify-between items-center">
            <b>Your morning brief</b>
            <button
              onClick={() => {
                setChip("For you");
                setShowAll(false);
                window.scrollTo(0, 0);
              }}
            >
              Tune picks →
            </button>
          </div>
          <div className="brief-grid">
            {shortlist.map(({ t, explanation }) => (
              <Link prefetch={false} key={t.id} href={`/t/${t.slug}`}>
                <small>
                  {changes[t.slug] ? "Updated · " : ""}
                  {explanation}
                </small>
                {t.name}
                <span className="block mt-2 text-sm font-normal font-sans leading-relaxed">
                  {t.lead?.text}
                </span>
              </Link>
            ))}
          </div>
        </section>
      )}
      <div className="index-bar">
        <h2 className="index-title">
          {q
            ? "Search results"
            : showHero
              ? "Elsewhere today"
              : chip === "All"
                ? "Trend index"
                : chip === "Saved"
                  ? "Reading list"
                  : chip === "For you"
                    ? "Your edition"
                    : chip === "Changes"
                      ? "Since last visit"
                      : "Trend index"}
        </h2>
        {showHero && lessons.length > 0 && <a href="#study">Morning study ↓</a>}
      </div>
      <div className="mt-4 flex items-center gap-3">
        <div className="sections flex flex-wrap gap-2">
          {chips.map((c) => (
            <button
              key={c}
              onClick={() => {
                setChip(c);
                setShowAll(false);
              }}
              aria-pressed={chip === c}
              aria-label={
                c === "Following" && followedChanged
                  ? `Following, ${followedChanged} changed since you last looked`
                  : undefined
              }
              className={`inline-flex h-8 shrink-0 items-center gap-1.5 rounded-full border px-4 text-[13px] ${chip === c ? "border-blue bg-blue font-semibold text-white" : "border-line2 bg-card text-grey hover:border-blue/60"}`}
            >
              {c}
              {c === "Following" && followedChanged > 0 && (
                <span
                  aria-hidden
                  className={`rounded-full px-1.5 font-mono text-[11px] font-bold ${chip === c ? "bg-white/25 text-white" : "bg-blue/20 text-blue"}`}
                >
                  {followedChanged}
                </span>
              )}
            </button>
          ))}
        </div>
      </div>
      {q && (
        <p className="mt-3 text-sm text-muted">
          Results for “{q}” ·{" "}
          <Link href="/" className="text-blue">
            clear
          </Link>
        </p>
      )}
      {hasChanges(diff) && (
        <SinceStrip
          label={sinceLabel(diff.since, clientNow ?? diff.since)}
          summary={diffSummary(diff)}
          onDismiss={() =>
            setVisit((prev) => (prev ? { ...prev, baseline: null } : prev))
          }
        />
      )}

      <div className="mt-4 grid gap-8 lg:grid-cols-[minmax(0,1fr)_320px]">
        <section className="min-w-0">
          {active.length === 0 && !showHero ? (
            <Empty
              chip={chip}
              hasInterests={
                !!(
                  interests.length +
                  companies.length +
                  stack.length +
                  recall.length +
                  follows.length +
                  saved.length
                )
              }
              hydrated={hydrated}
              q={q}
            />
          ) : (
            <ol
              className="flex flex-col gap-2.5"
              aria-label="Trends, most important first"
            >
              {visible.map((t) => (
                <TrendRow
                  reason={
                    chip === "For you"
                      ? reasons.get(t.slug)
                      : chip === "Changes"
                        ? changeText(changes[t.slug])
                        : undefined
                  }
                  key={t.id}
                  t={t}
                  change={changes[t.slug]}
                  follow={followed[t.slug]}
                />
              ))}
            </ol>
          )}
          {active.length > PAGE && (
            <button
              onClick={() => setShowAll((v) => !v)}
              className="mt-3 h-10 w-full rounded-xl border border-line bg-card text-[13px] font-semibold text-grey hover:border-line2 hover:text-ink2"
            >
              {showAll ? "Show fewer" : `Show ${active.length - PAGE} more`}
            </button>
          )}
        </section>
        <aside className="min-w-0 space-y-6">
          {showHero && <StudyDeck topics={lessons} />}
          {signal}
          <BreakoutRail breakouts={breakouts} />
        </aside>
      </div>
    </div>
  );
}

function Hero({
  t,
  reason,
  change,
  follow,
}: {
  t: RankedTopic;
  reason?: string;
  change?: Change[];
  follow?: FollowChange;
}) {
  return (
    <article className="front">
      <div className="lead-copy">
        <div className="sec">
          01 &nbsp; / &nbsp; {t.must_know ? "Must know" : "Top story"} &nbsp; ·
          &nbsp; {t.category ?? "Technology"}
        </div>
        <h1>
          <Link href={`/t/${t.slug}`}>{t.name}</Link>
        </h1>
        {reason && (
          <div className="text-blue text-xs font-semibold">{reason}</div>
        )}
        {t.lead && <p>{t.lead.text}</p>}
        {t.audience && (
          <div className="audience">
            <b>For </b>
            {t.audience.text}
          </div>
        )}
        <div className="byline" aria-label="Story sources">
          {t.references.map((s) => (
            <a
              key={s.id}
              href={s.url}
              target="_blank"
              rel="noopener noreferrer"
            >
              {s.kind === "primary"
                ? hostOf(s.url)
                : s.kind === "origin"
                  ? "Origin"
                  : s.kind === "discussion"
                    ? "Discussion"
                    : "Comment"}{" "}
              ↗
            </a>
          ))}
        </div>
        <div className="judgement">
          <span>Evidence</span>
          <VerdictBadge v={t.legit} />
          {change && <ChangeDot c={change} />}
          {t.affects && <AffectsYou />}
          {follow && <FollowChangeBadge c={follow} />}
        </div>
        <div className="lead-actions">
          <Link className="read" href={`/t/${t.slug}`}>
            {t.action === "try" ? "See how to try it" : "Read the story"} →
          </Link>
          <FollowButton slug={t.slug} />
          <Save slug={t.slug} />
        </div>
      </div>
      <div className="print" aria-hidden />
    </article>
  );
}

function TrendRow({
  t,
  change,
  follow,
  reason,
}: {
  reason?: string;
  t: RankedTopic;
  change?: Change[];
  follow?: FollowChange;
}) {
  return (
    <li className="entry">
      <span className="number">{String(t.rank).padStart(2, "0")}</span>
      <div className="min-w-0">
        <Link href={`/t/${t.slug}`}>
          {reason && (
            <div className="text-blue text-xs font-semibold mb-1">{reason}</div>
          )}
          <h3>{t.name}</h3>
          <div className="flex flex-wrap items-center gap-2">
            {t.must_know && <strong className="text-orange">Must know</strong>}
            <span>
              {t.category} · {t.source_count} sources
            </span>
            <VerdictBadge v={t.legit} small />
            <ActionChip a={t.action} />
            {change && <ChangeDot c={change} />}
            {t.affects && <AffectsYou />}
            {follow && <FollowChangeBadge c={follow} />}
          </div>
        </Link>
        {t.lead && (
          <p className="row-summary">
            {t.lead.text} <Link href={`/t/${t.slug}#sources`}>Sources ↗</Link>
          </p>
        )}
        {t.why.length > 0 && (
          <details>
            <summary>Why it ranks here</summary>
            {t.why.join(" · ")}
          </details>
        )}
      </div>
      <div className="flex flex-col items-end">
        <FollowButton slug={t.slug} />
        <Save slug={t.slug} />
      </div>
    </li>
  );
}

function Empty({
  chip,
  hasInterests,
  hydrated,
  q,
}: {
  chip: Chip;
  hasInterests: boolean;
  hydrated: boolean;
  q: string;
}) {
  let msg = "No stories with a sourced explanation are ready yet.";
  if (q) msg = `No trends match “${q}”.`;
  else if (chip === "For you")
    msg =
      hydrated && !hasInterests
        ? "Pick a few interests (Interests) and matching trends show up here."
        : "No current trends match your interests. Check back after the next update.";
  else if (chip === "Saved")
    msg = "Save a story to read it here while it’s on the radar.";
  else if (chip === "Changes") msg = "No changes since your last visit.";
  else if (chip === "Following")
    msg = "You aren't following any trends that are on the radar right now.";
  else if (chip !== "All")
    msg = `No ${chip.toLowerCase()} trends on the radar right now.`;
  return (
    <div className="card px-6 py-12 text-center text-sm text-muted">{msg}</div>
  );
}

const NO_CHANGES: Record<string, Change[]> = {};

function changeText(cs: Change[]): string {
  return (
    cs
      .map((c) =>
        c.kind === "new"
          ? "New"
          : c.kind === "up"
            ? `Moved up ${c.n}`
            : `Verdict changed from ${c.from.replace("_", " ")} to ${c.to.replace("_", " ")}`,
      )
      .join(", ") + " since your last visit"
  );
}

/** Small blue dot on rows that changed since the last visit. */
function ChangeDot({ c }: { c: Change[] }) {
  const text = changeText(c);
  return (
    <span
      title={text}
      className="inline-flex size-2 shrink-0 rounded-full bg-blue shadow-[0_0_0_3px_rgba(79,140,255,.18)]"
    >
      <span className="sr-only">{text}</span>
    </span>
  );
}

function SinceStrip({
  label,
  summary,
  onDismiss,
}: {
  label: string;
  summary: string;
  onDismiss: () => void;
}) {
  return (
    <div
      role="status"
      className="fade-in mt-3 flex items-center gap-3 rounded-xl border border-blue/35 bg-blue/[.07] py-2 pl-4 pr-2 text-[13px]"
    >
      <span aria-hidden className="size-2 shrink-0 rounded-full bg-blue" />
      <p className="min-w-0 flex-1 text-ink2">
        <span className="font-semibold text-ink">Since {label}:</span> {summary}
      </p>
      <button
        onClick={onDismiss}
        aria-label="Dismiss changes since your last visit"
        className="flex size-8 shrink-0 items-center justify-center rounded-lg text-muted hover:bg-white/5 hover:text-ink"
      >
        ✕
      </button>
    </div>
  );
}
