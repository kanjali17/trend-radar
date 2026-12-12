// Keep this module free of runtime imports (type-only imports are fine): the unit tests load it
// directly with Node's type stripping, which cannot resolve extensionless relative imports.
import type {
  Action, BreakoutCard, ClaimVerdict, Cited, Explainer, GlossaryTerm, LegitRow, Source, Take, TimelineEvent, Verdict,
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

/** Models sometimes copy the numbering into prose ("... than Adam [1, 2]."); the UI renders its own chips. */
export const stripInlineCites = (text: string) => text.replace(/(?:^\s*|\s+)(?:\[\d{1,2}(?:\s*[,;–-]\s*\d{1,2})*\])+(?=[\s.,;:!?)]|$)/g, "").trim();

/** Strip copied numbers from claim and finding, and drop rows left with nothing to say. */
function cleanRows<R extends { claim: string; finding: string }>(rows: R[]): R[] {
  return rows.map((r) => ({ ...r, claim: stripInlineCites(r.claim ?? ""), finding: stripInlineCites(r.finding ?? "") }))
    .filter((r) => r.claim && r.finding);
}

/** True when there is at least one id and every id is a numbered source. Missing or null ids (old rows) are uncited. */
export const isCited = (ids: number[] | null | undefined, num: CiteNumbers): ids is number[] =>
  Array.isArray(ids) && ids.length > 0 && ids.every((id) => num[id]);
const valid = isCited;

/**
 * A generated one-liner (affects, Skip reason, claim summary) with the ids that back it, or
 * `{ text: null, ids: [] }` when it is blank or not fully cited. Render `ids` as citation chips.
 */
export function citedText(text: string | null | undefined, ids: number[] | null | undefined, num: CiteNumbers) {
  const clean = text ? stripInlineCites(text) : "";
  return clean && isCited(ids, num) ? { text: clean, ids } : { text: null, ids: [] as number[] };
}

const sentences = new Intl.Segmenter("en", { granularity: "sentence" });

/** Keep the complete reference set even when a summary block has several sentences. */
export function editionLead(summary: Cited[], num: CiteNumbers): Cited | null {
  const first = summary.find(c => c.text.trim() && isCited(c.source_ids, num));
  if (!first) return null;
  const sentence = sentences.segment(first.text.trim())[Symbol.iterator]().next().value;
  return sentence ? { text: sentence.segment.trim(), source_ids: first.source_ids } : null;
}

/** Keep only cited elements whose sources all exist. */
export function sourced(ex: Explainer | null, num: CiteNumbers) {
  const cited = (xs: Cited[] | null) => (xs ?? [])
    .map((c) => ({ ...c, text: c.text ? stripInlineCites(c.text) : c.text }))
    .filter((c) => c.text && valid(c.source_ids, num));
  return {
    summary: cited(ex?.summary ?? null),
    eli5: cited(ex?.eli5 ?? null),
    legit: cleanRows((ex?.legit_rows ?? []).filter((r: LegitRow) => valid(r.source_ids, num))),
    takes: (ex?.takes ?? []).filter((t: Take) => t.text && num[t.source_id]),
    timeline: (ex?.timeline ?? []).filter((e: TimelineEvent) => num[e.source_id])
      .map((e: TimelineEvent) => ({ ...e, event: stripInlineCites(e.event ?? "") })).filter((e: TimelineEvent) => e.event),
    glossary: (ex?.glossary ?? []).filter((g: GlossaryTerm) => g.term && g.definition && valid(g.source_ids, num))
      .map((g: GlossaryTerm) => ({ ...g, definition: stripInlineCites(g.definition) })).filter((g: GlossaryTerm) => g.definition),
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
  const affects = citedText(ex?.affects, ex?.affects_source_ids, num);
  // A Skip whose reason is uncited loses the reason, and shownAction then drops the Skip itself.
  const reason = citedText(ex?.action_reason, ex?.action_source_ids, num);
  return {
    ...s,
    verdict,
    confidence: s.legit.length > 0 ? ex?.legit_confidence ?? null : null,
    action: shownAction(ex && { ...ex, action_reason: reason.text }, s.summary.length > 0),
    topTake: s.takes.find((k) => k.side === "bull") ?? s.takes[0] ?? null,
    affects: affects.text,
    affectsIds: affects.ids,
    actionReason: reason.text,
    actionReasonIds: reason.ids,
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
    glossary: p.glossary,
    legit_verdict: p.verdict,
    legit_confidence: p.confidence,
    action: p.action,
    affects: p.affects,
    affects_source_ids: p.affectsIds,
    action_reason: p.actionReason,
    action_source_ids: p.actionReasonIds,
  };
}

const CLAIM_VERDICTS: readonly ClaimVerdict[] = ["checks_out", "overstated", "unverified", "false"];

type ClaimFields = Pick<BreakoutCard, "claim_rows" | "verdict"> &
  Partial<Pick<BreakoutCard, "claim_summary" | "claim_summary_source_ids">>;

/**
 * The single rule for a breakout's claim check, used by the rail and the Breakout page: keep claim
 * rows whose sources all exist; with none left the verdict is "unverified". The claim summary is
 * shown only when it is cited.
 */
export function presentClaimCheck(b: ClaimFields, num: CiteNumbers) {
  const rows = cleanRows((b.claim_rows ?? []).filter((r) => valid(r.source_ids, num)));
  const verdict: ClaimVerdict =
    rows.length > 0 && b.verdict && CLAIM_VERDICTS.includes(b.verdict) ? b.verdict : "unverified";
  const summary = citedText(b.claim_summary, b.claim_summary_source_ids, num);
  return { rows, verdict, claimSummary: summary.text, claimSummaryIds: summary.ids };
}

/** Citation numbers for a breakout's sources, in the order given (the Breakout page orders by id). */
export function numberInOrder(sources: Pick<Source, "id">[]): CiteNumbers {
  const num: CiteNumbers = {};
  sources.forEach((s, i) => (num[s.id] = i + 1));
  return num;
}

/** Publication gate shared by the index and direct links. Never use an uncited one-liner. */
export function readableStory(sourceCount: number, ex: Explainer | null,
  sources: Pick<Source,"id"|"kind"|"url">[]) {
  if (sourceCount < 2 || !ex) return null;
  const {num} = numberSources(sources.filter(s => {
    try { return ["https:", "http:"].includes(new URL(s.url).protocol); }
    catch { return false; }
  }));
  const clean = normalizeExplainer(ex, num);
  if (!clean) return null;
  const usable = (blocks: Cited[] | null) => (blocks ?? []).filter(c =>
    c.text.split(/\s+/).length >= 4 &&
    !/^(?:no (?:sourced )?(?:summary|information|details|description)\b|(?:summary|information|details) (?:unavailable|not available)|coming soon\b)/i.test(c.text));
  const regular = usable(clean.summary);
  const simple = usable(clean.eli5);
  const summary = regular.length ? regular : simple;
  const lead = editionLead(summary, num);
  if (!lead) return null;
  return {lead, explainer: {...clean, summary, eli5: regular.length ? simple : []}};
}
