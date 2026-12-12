import type { Action, ClaimVerdict, Verdict } from "@/lib/types";

const VERDICT: Record<Verdict | ClaimVerdict, [string, string]> = {
  verified: ["green", "Verified"],
  mixed: ["amber", "Mixed"],
  mostly_hype: ["red", "Mostly hype"],
  too_early: ["grey", "Too early"],
  checks_out: ["green", "Checks out"],
  overstated: ["amber", "Overstated"],
  unverified: ["grey", "Unverified"],
  false: ["red", "False"],
};
const HELP: Record<Verdict | ClaimVerdict, string> = {
  verified: "Primary sources (paper, repo, model card) back the main claims.",
  mixed: "Some claims hold up against the primary sources, some don't.",
  mostly_hype: "The primary sources don't support most of what people are saying.",
  too_early: "Not enough primary sources yet to judge.",
  checks_out: "The linked evidence supports the post's claims.",
  overstated: "There's something real here, but the post claims more than the evidence shows.",
  unverified: "No paper, repo, demo or data linked, so the claim can't be checked yet.",
  false: "The evidence contradicts the post.",
};
const TONE: Record<string, string> = {
  green: "bg-green/12 text-green border-green/35",
  amber: "bg-amber/12 text-amber border-amber/35",
  red: "bg-red/12 text-red border-red/35",
  grey: "bg-grey/12 text-grey border-grey/35",
};

export function VerdictBadge({ v, small }: { v: Verdict | ClaimVerdict | null; small?: boolean }) {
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
  try: ["▶", "Try it", "#4f8cff"],
  read: ["▤", "Read it", "#b48cff"],
  skip: ["–", "Skip", "#8a96b3"],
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

export function Logo() {
  return (
    <span className="inline-flex size-[22px] items-center justify-center rounded-full border-2 border-blue">
      <span className="size-2 rounded-full bg-orange" />
    </span>
  );
}
