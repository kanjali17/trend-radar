import { moodOf, moodShift, type Mood } from "@/lib/signal";

const SEGMENTS: { key: keyof Mood; label: string; cls: string }[] = [
  { key: "positive", label: "Positive", cls: "bg-green" },
  { key: "mixed", label: "Mixed", cls: "bg-amber" },
  { key: "skeptical", label: "Skeptical", cls: "bg-red" },
  { key: "neutral", label: "Neutral", cls: "bg-grey/40" },
];

const TONE = { love: "text-green", positive: "text-green", split: "text-amber", skeptical: "text-red", quiet: "text-grey" };

/** Stacked bar of credibility-weighted stance shares, with a plain-words label. */
export function MoodBar({ mood, big = false }: { mood: Mood; big?: boolean }) {
  const m = moodOf(mood);
  const pct = (k: keyof Mood) => Math.round(mood[k] * 100);
  const summary = SEGMENTS.map((s) => `${pct(s.key)}% ${s.label.toLowerCase()}`).join(", ");
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <span className={`font-semibold ${big ? "text-lg" : "text-[13px]"} ${TONE[m.kind]}`}>{m.label}</span>
        <span className="font-mono text-[11px] text-muted">
          <span className="text-green">{pct("positive")}%</span> · <span className="text-red">{pct("skeptical")}%</span>
        </span>
      </div>
      <div role="img" aria-label={`Mood: ${summary}`}
        className={`mood-seg mt-1.5 flex w-full overflow-hidden rounded-full bg-line ${big ? "h-3" : "h-2"}`}>
        {SEGMENTS.map((s) => mood[s.key] > 0 && (
          <span key={s.key} title={`${s.label} ${pct(s.key)}%`} className={`h-full ${s.cls}`}
            style={{ width: `${mood[s.key] * 100}%` }} />
        ))}
      </div>
    </div>
  );
}

/** "Mood flipped" or "▲ 12 pts since yesterday". Nothing for small moves. */
export function MoodShift({ prev, cur }: { prev: Mood | null; cur: Mood }) {
  const s = moodShift(prev, cur);
  if (!s || Math.abs(s.delta) < 10) return null;
  const up = s.delta > 0;
  if (s.flipped) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-purple/40 bg-purple/15 px-2 py-0.5 text-[11px] font-bold text-purple"
        title={`Mood score moved ${s.delta > 0 ? "+" : ""}${s.delta} points since the last run`}>
        ⇄ Mood flipped {up ? "positive" : "skeptical"}
      </span>
    );
  }
  return (
    <span className={`font-mono text-[11px] font-semibold ${up ? "text-green" : "text-red"}`} title="Mood score change since the last run">
      {up ? "▲" : "▼"} {Math.abs(s.delta)} pts
    </span>
  );
}
