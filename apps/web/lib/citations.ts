import type { Cited, Explainer, LegitRow, Source, Take, TimelineEvent } from "./types";

export const GROUPS: { kind: Source["kind"]; label: string }[] = [
  { kind: "origin", label: "Where it started" },
  { kind: "primary", label: "Primary source" },
  { kind: "discussion", label: "Best discussions" },
  { kind: "post", label: "What developers are saying" },
  { kind: "x_post", label: "Notable posts on X" },
];

/** Number sources in display order (grouped), and keep only cited elements whose sources exist. */
export function numberSources(sources: Source[]) {
  const ordered = GROUPS.flatMap((g) => sources.filter((s) => s.kind === g.kind));
  const num: Record<number, number> = {};
  ordered.forEach((s, i) => (num[s.id] = i + 1));
  return { ordered, num };
}

const valid = (ids: number[] | undefined, num: Record<number, number>) =>
  Array.isArray(ids) && ids.length > 0 && ids.every((id) => num[id]);

export function sourced(ex: Explainer | null, num: Record<number, number>) {
  const cited = (xs: Cited[] | null) => (xs ?? []).filter((c) => c.text && valid(c.source_ids, num));
  return {
    summary: cited(ex?.summary ?? null),
    eli5: cited(ex?.eli5 ?? null),
    legit: (ex?.legit_rows ?? []).filter((r: LegitRow) => valid(r.source_ids, num)),
    takes: (ex?.takes ?? []).filter((t: Take) => num[t.source_id]),
    timeline: (ex?.timeline ?? []).filter((e: TimelineEvent) => num[e.source_id]),
  };
}
