"use client";
import {
  PersonalBrief,
  Save,
  recallKey,
  stackKey,
  savedKey,
} from "./PersonalBrief";
import { personalize } from "@/lib/personal";
import { byImportance } from "@/lib/foryou";
import { StudyDeck } from "./StudyDeck";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { hostOf, sourcesLabel } from "@/lib/format";
import { ActionChip, AffectsYou, VerdictBadge } from "./ui";
import { BreakoutRail } from "./BreakoutRail";
import { FollowButton, FollowChangeBadge, useSeen } from "./Follow";
import { Onboarding } from "./Onboarding";
import { EMPTY, KEYS, useLocal, useNow, useStorageAvailable } from "@/lib/local";
import { applyHidden, hide, HIDDEN_KEY, parseHidden, unhide, type HiddenMap } from "@/lib/hidden";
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
  const [hiddenRaw, setHidden] = useLocal<HiddenMap>(HIDDEN_KEY, NONE);
  const hidden = useMemo(() => parseHidden(hiddenRaw), [hiddenRaw]);
  const hiddenCount = Object.keys(hidden).length;
  // The story just dismissed, for the Undo bar.
  const [lastHidden, setLastHidden] = useState<{ slug: string; name: string } | null>(null);
  const dismiss = (t: RankedTopic) => {
    setHidden((prev) => hide(parseHidden(prev), t, Date.now()));
    setLastHidden({ slug: t.slug, name: t.name });
  };
  useEffect(() => {
    if (!lastHidden) return;
    const id = setTimeout(() => setLastHidden(null), 8000);
    return () => clearTimeout(id);
  }, [lastHidden]);
  const undo = () => {
    if (lastHidden) setHidden((prev) => unhide(parseHidden(prev), lastHidden.slug));
    setLastHidden(null);
  };
  const [seen, setSeen] = useSeen();
  const clientNow = useNow();
  const now =
    clientNow ?? (topics[0] ? new Date(topics[0].updated_at).getTime() : 0);

  // Dismissed stories are gone and the next one takes their place; similar ones sink.
  const ranked = useMemo(
    () => applyHidden(rankTopics(topics, interests, now), hidden),
    [topics, interests, now, hidden],
  );
  // Row numbers: position on this reader's radar, so the next story takes a hidden one's number.
  const position = useMemo(
    () => new Map(ranked.map((t, i) => [t.slug, i + 1])),
    [ranked],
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

  const personal = byImportance(personalize(
    ranked,
    [...interests, ...companies, ...stack],
    recall,
    follows,
    saved,
    Object.keys(changes),
  ));
  const reasons = new Map(personal.map((x) => [x.t.slug, x.reason]));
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
  const active = filtered.filter((t) => !(showHero && t.id === hero.id));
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
          <PersonalBrief />
        </div>
      )}
      {showHero && (
        <Hero
          t={hero}
          change={changes[hero.slug]}
          follow={followed[hero.slug]}
          onHide={dismiss}
        />
      )}
      {showHero && personal.some((x) => x.t.id !== hero.id) && (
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
            {personal
              .filter((x) => x.t.id !== hero.id)
              .slice(0, 3)
              .map(({ t, reason }) => (
                <Link prefetch={false} key={t.id} href={`/t/${t.slug}`}>
                  <small>
                    {changes[t.slug] ? "Updated · " : ""}
                    {reason}
                  </small>
                  {t.name}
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
                  n={position.get(t.slug) ?? t.rank}
                  change={changes[t.slug]}
                  follow={followed[t.slug]}
                  onHide={dismiss}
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
          {hiddenCount > 0 && (
            <p className="mt-3 text-center text-[12.5px] text-muted">
              {hiddenCount === 1 ? "1 story" : `${hiddenCount} stories`} marked
              not interested; stories like them are shown lower.{" "}
              <button
                className="text-blue hover:underline"
                onClick={() => {
                  setHidden(NONE);
                  setLastHidden(null);
                }}
              >
                Show them again
              </button>
            </p>
          )}
        </section>
        <aside className="min-w-0 space-y-6">
          {showHero && <StudyDeck topics={lessons} />}
          {signal}
          <BreakoutRail breakouts={breakouts} />
        </aside>
      </div>
      {lastHidden && (
        <div
          role="status"
          className="fade-in fixed inset-x-0 bottom-4 z-50 mx-auto flex w-fit max-w-[92vw] items-center gap-3 rounded-xl border border-line2 bg-card py-2 pl-4 pr-2 text-[13px] text-ink2 shadow-lg"
        >
          <span className="min-w-0 truncate">
            Hidden “{lastHidden.name}”. You’ll see fewer stories like it.
          </span>
          <button
            onClick={undo}
            className="h-8 shrink-0 rounded-lg px-3 font-semibold text-blue hover:bg-white/5"
          >
            Undo
          </button>
          <button
            onClick={() => setLastHidden(null)}
            aria-label="Close"
            className="flex size-8 shrink-0 items-center justify-center rounded-lg text-muted hover:bg-white/5 hover:text-ink"
          >
            ✕
          </button>
        </div>
      )}
    </div>
  );
}

const NONE: HiddenMap = {};

/** "Not interested": hides the story; the next one fills its place. */
function NotInterested({ t, onHide }: { t: RankedTopic; onHide: (t: RankedTopic) => void }) {
  if (!useStorageAvailable()) return null;
  return (
    <button
      className="p-2 text-[12.5px] text-muted hover:text-ink"
      onClick={() => onHide(t)}
      aria-label={`Not interested in ${t.name}`}
      title="Hide this story and show fewer like it"
    >
      Not interested
    </button>
  );
}

function Hero({
  t,
  change,
  follow,
  onHide,
}: {
  t: RankedTopic;
  change?: Change[];
  follow?: FollowChange;
  onHide: (t: RankedTopic) => void;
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
          <NotInterested t={t} onHide={onHide} />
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
  onHide,
  n,
}: {
  n: number;
  reason?: string;
  t: RankedTopic;
  change?: Change[];
  follow?: FollowChange;
  onHide: (t: RankedTopic) => void;
}) {
  return (
    <li className="entry">
      <span className="number">{String(n).padStart(2, "0")}</span>
      <div className="min-w-0">
        <Link href={`/t/${t.slug}`}>
          {reason && (
            <div className="text-blue text-xs font-semibold mb-1">{reason}</div>
          )}
          <h3>{t.name}</h3>
          <div className="flex flex-wrap items-center gap-2">
            {t.must_know && <strong className="text-orange">Must know</strong>}
            <span>
              {t.category} · {sourcesLabel(t)}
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
        <NotInterested t={t} onHide={onHide} />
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
  let msg =
    "Nothing here yet. The radar fills up as the pipeline finds topics on two or more sources.";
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
