import type { Action, ClaimVerdict, Verdict } from "@/lib/types";
import { heatColor } from "@/lib/format";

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

export function Spark({ values, w = 110, h = 34, end }: { values: number[]; w?: number; h?: number; end?: string }) {
  if (values.length < 2) {
    return <svg width={w} height={h}><line x1={0} x2={w} y1={h - 2} y2={h - 2} stroke="#1c2540" strokeWidth={2} strokeDasharray="4 4" /></svg>;
  }
  const max = 100;
  const pts = values.map((v, i) => `${((i / (values.length - 1)) * w).toFixed(1)},${(h - (Math.max(v, 2) / max) * h).toFixed(1)}`).join(" ");
  const col = end ?? heatColor(values[values.length - 1]);
  let hash = 0;
  for (const c of pts + col) hash = (hash * 31 + c.charCodeAt(0)) | 0;
  const id = `g${(hash >>> 0).toString(36)}`;
  return (
    <svg width={w} height={h} style={{ overflow: "visible" }} aria-hidden>
      <defs>
        <linearGradient id={id} x1="0" x2="1">
          <stop offset="0" stopColor="#4f8cff" />
          <stop offset="1" stopColor={col} />
        </linearGradient>
      </defs>
      <polyline className="spark-line" points={pts} fill="none" stroke={`url(#${id})`} strokeWidth={2.5}
        strokeLinecap="round" strokeLinejoin="round" pathLength={1} />
    </svg>
  );
}

export function HeatBar({ h }: { h: number }) {
  const col = heatColor(h);
  return (
    <div className="flex flex-col gap-1.5" title="Heat 0–100: how fast discussion is growing versus its usual level, across sources">
      <span className="font-mono text-[19px] font-bold leading-none" style={{ color: col }}>{Math.round(h)}</span>
      <div className="h-[5px] w-16 rounded bg-line">
        <div className="h-[5px] rounded" style={{ width: `${Math.max(2, h)}%`, background: `linear-gradient(90deg,#4f8cff,${col})` }} />
      </div>
    </div>
  );
}

export function Logo() {
  return (
    <span className="inline-flex size-[22px] items-center justify-center rounded-full border-2 border-blue">
      <span className="size-2 rounded-full bg-orange" />
    </span>
  );
}
