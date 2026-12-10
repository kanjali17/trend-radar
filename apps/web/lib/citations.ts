// Keep this module free of runtime imports (type-only imports are fine): the unit tests load it
// directly with Node's type stripping, which cannot resolve extensionless relative imports.
import type {
  Action, BreakoutCard, ClaimVerdict, Cited, Explainer, LegitRow, Source, Take, TimelineEvent, Verdict,
} from "./types";

export const GROUPS: { kind: Source["kind"]; label: string }[] = [
  { kind: "origin", label: "Where it started" },
  { kind: "primary", label: "Primary source" },
  { kind: "discussion", label: "Best discussions" },
  { kind: "post", label: "What developers are saying" },
  { kind: "x_post", label: "Notable posts on X" },
];

/** Source id → citation number. A cited id is valid only if it is a key here. */
export type CiteNumbers = Record<number, number>;

/** Number sources in display order (grouped). Sources of an unknown kind are not numbered. */
export function numberSources<S extends Pick<Source, "id" | "kind">>(sources: S[]) {
  const ordered = GROUPS.flatMap((g) => sources.filter((s) => s.kind === g.kind));
  const num: CiteNumbers = {};
  ordered.forEach((s, i) => (num[s.id] = i + 1));
  return { ordered, num };
}

const valid = (ids: number[] | undefined, num: CiteNumbers) =>
  Array.isArray(ids) && ids.length > 0 && ids.every((id) => num[id]);

/** Keep only cited elements whose sources all exist. */
export function sourced(ex: Explainer | null, num: CiteNumbers) {
  const cited = (xs: Cited[] | null) => (xs ?? []).filter((c) => c.text && valid(c.source_ids, num));
  return {
    summary: cited(ex?.summary ?? null),
    eli5: cited(ex?.eli5 ?? null),
    legit: (ex?.legit_rows ?? []).filter((r: LegitRow) => valid(r.source_ids, num)),
    takes: (ex?.takes ?? []).filter((t: Take) => t.text && num[t.source_id]),
    timeline: (ex?.timeline ?? []).filter((e: TimelineEvent) => num[e.source_id]),
  };
}

const VERDICTS: readonly Verdict[] = ["verified", "mixed", "mostly_hype", "too_early"];
const ACTIONS: readonly Action[] = ["try", "read", "skip"];
const isHttp = (u: string | null | undefined) => !!u && /^https?:\/\//i.test(u);

type ActionFields = Pick<Explainer, "action" | "action_url" | "action_reason">;

/**
 * The action we show, or null. Try/Read need a link and Skip needs a reason (spec §1), and we only
 * recommend anything when at least one summary sentence survived the citation check.
 */
export function shownAction(ex: ActionFields | null, hasSourcedSummary: boolean): Action | null {
  const a = ex?.action;
  if (!a || !ACTIONS.includes(a) || !hasSourcedSummary) return null;
  if (a === "skip") return ex.action_reason?.trim() ? a : null;
  return isHttp(ex.action_url) ? a : null;
}

/**
 * The single rule for what a topic shows, used by the Radar (rows + hero) and the Trend page so the
 * two always agree. Verdict is "too_early" unless a legit row with valid sources survives.
 */
export function presentExplainer(ex: Explainer | null, num: CiteNumbers) {
  const s = sourced(ex, num);
  const verdict: Verdict =
    s.legit.length > 0 && ex?.legit_verdict && VERDICTS.includes(ex.legit_verdict) ? ex.legit_verdict : "too_early";
  return {
    ...s,
    verdict,
    confidence: s.legit.length > 0 ? ex?.legit_confidence ?? null : null,
    action: shownAction(ex, s.summary.length > 0),
    topTake: s.takes.find((k) => k.side === "bull") ?? s.takes[0] ?? null,
  };
}

/**
 * The explainer with unsourced elements removed and verdict/action replaced by what
 * presentExplainer shows. Idempotent, so components that filter again get the same result.
 */
export function normalizeExplainer(ex: Explainer | null, num: CiteNumbers): Explainer | null {
  if (!ex) return null;
  const p = presentExplainer(ex, num);
  return {
    ...ex,
    summary: p.summary,
    eli5: p.eli5,
    legit_rows: p.legit,
    takes: p.takes,
    timeline: p.timeline,
    legit_verdict: p.verdict,
    legit_confidence: p.confidence,
    action: p.action,
  };
}

const CLAIM_VERDICTS: readonly ClaimVerdict[] = ["checks_out", "overstated", "unverified", "false"];

/**
 * The single rule for a breakout's claim check, used by the rail and the Breakout page: keep claim
 * rows whose sources all exist; with none left the verdict is "unverified".
 */
export function presentClaimCheck(b: Pick<BreakoutCard, "claim_rows" | "verdict">, num: CiteNumbers) {
  const rows = (b.claim_rows ?? []).filter((r) => valid(r.source_ids, num));
  const verdict: ClaimVerdict =
    rows.length > 0 && b.verdict && CLAIM_VERDICTS.includes(b.verdict) ? b.verdict : "unverified";
  return { rows, verdict };
}

/** Citation numbers for a breakout's sources, in the order given (the Breakout page orders by id). */
export function numberInOrder(sources: Pick<Source, "id">[]): CiteNumbers {
  const num: CiteNumbers = {};
  sources.forEach((s, i) => (num[s.id] = i + 1));
  return num;
}
