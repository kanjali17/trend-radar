import type { Action, ClaimVerdict, Verdict } from "@/lib/types";

type Badge = Verdict | ClaimVerdict | "question";

const VERDICT: Record<Badge, [string, string]> = {
  verified: ["green", "Verified"],
  mixed: ["amber", "Mixed"],
  mostly_hype: ["red", "Mostly hype"],
  too_early: ["grey", "Too early"],
  checks_out: ["green", "Checks out"],
  overstated: ["amber", "Overstated"],
  unverified: ["grey", "Unverified"],
  false: ["red", "False"],
  question: ["grey", "Question"],
};
const HELP: Record<Badge, string> = {
  verified: "Primary sources (paper, repo, model card) back the main claims.",
  mixed: "Some claims hold up against the primary sources, some don't.",
  mostly_hype: "The primary sources don't support most of what people are saying.",
  too_early: "Not enough primary sources yet to judge.",
  checks_out: "The linked evidence supports the post's claims.",
  overstated: "There's something real here, but the post claims more than the evidence shows.",
  unverified: "No paper, repo, demo or data linked, so the claim can't be checked yet.",
  false: "The evidence contradicts the post.",
  question: "The post asks a question rather than making a claim, so there is nothing to check.",
};
const TONE: Record<string, string> = {
  green: "bg-green/12 text-green border-green/35",
  amber: "bg-amber/12 text-amber border-amber/35",
  red: "bg-red/12 text-red border-red/35",
  grey: "bg-grey/12 text-grey border-grey/35",
};

export function VerdictBadge({ v, small }: { v: Badge | null; small?: boolean }) {
  const [tone, label] = VERDICT[v ?? "too_early"];
  return (
    <span title={HELP[v ?? "too_early"]} className={`inline-flex cursor-help items-center whitespace-nowrap rounded-full border font-semibold ${TONE[tone]} ${small ? "px-2 py-0.5 text-[11px]" : "px-2.5 py-1 text-xs"}`}>
      {label}
    </span>
  );
}

const ACTION_HELP: Record<Action, string> = {
  try: "There's something runnable: a repo, demo or quickstart.",
  read: "The value is in a paper or write-up.",
  skip: "Only matters to a narrow audience.",
};
const ACTION: Record<Action, [string, string, string]> = {
  try: ["▶", "Try it", "#993719"],
  read: ["▤", "Read it", "#614189"],
  skip: ["–", "Skip", "#48554a"],
};

export function ActionChip({ a }: { a: Action | null }) {
  if (!a) return null;
  const [icon, label, col] = ACTION[a];
  return (
    <span title={ACTION_HELP[a]} className="inline-flex items-center gap-1 whitespace-nowrap rounded-full border px-2 py-0.5 text-[11px] font-semibold"
      style={{ background: `${col}22`, color: col, borderColor: `${col}55` }}>
      {icon} {label}
    </span>
  );
}

export function AffectsYou() {
  return <span className="whitespace-nowrap text-[11px] font-bold text-green">● Affects you</span>;
}
