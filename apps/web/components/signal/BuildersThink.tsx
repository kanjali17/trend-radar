import { MoodBar, MoodShift } from "./MoodBar";
import { VoiceQuote } from "./VoiceQuote";
import { byStance, moodScore, receiptLines, whoIsTalking, type MoodRow, type SignalPost, type Stance } from "@/lib/signal";
import { fmtNum } from "@/lib/format";

const TITLE: Record<Stance, [string, string]> = {
  positive: ["Positive", "text-green"],
  skeptical: ["Skeptical", "text-red"],
  mixed: ["Mixed", "text-amber"],
  neutral: ["Neutral or news", "text-grey"],
};

/** Daily mood score as a small line from -100 to 100. */
function MoodTrend({ moods }: { moods: MoodRow[] }) {
  if (moods.length < 2) return null;
  const w = 160, h = 36;
  const t0 = Date.parse(moods[0].day);
  const span = Math.max(1, Date.parse(moods[moods.length - 1].day) - t0);
  const pts = moods.map((m) => [((Date.parse(m.day) - t0) / span) * w, h / 2 - (moodScore(m) / 100) * (h / 2 - 3)]);
  return (
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} role="img" aria-label={`Mood score from ${moods[0].day} to ${moods[moods.length - 1].day}`} className="shrink-0">
      <line x1="0" x2={w} y1={h / 2} y2={h / 2} stroke="#24304f" strokeDasharray="3 3" />
      <polyline fill="none" stroke="#4f8cff" strokeWidth="2" points={pts.map((p) => p.join(",")).join(" ")} />
      <circle cx={pts[pts.length - 1][0]} cy={pts[pts.length - 1][1]} r="3" fill="#ff8a3d" />
    </svg>
  );
}

/** Trend page section: the mood, who is talking, and every credible post by stance. */
export function BuildersThink({ moods: all, posts }: { moods: MoodRow[]; posts: SignalPost[] }) {
  const moods = all.filter((m) => m.kept > 0);
  const cur = moods[moods.length - 1];
  if (!cur || !posts.length) {
    return (
      <p className="card px-4 py-5 text-sm text-muted">
        No credible voices on this yet. The Signal reads tech X and Hacker News each morning for the top trends.
      </p>
    );
  }
  const dayBefore = new Date(Date.parse(cur.day) - 86400_000).toISOString().slice(0, 10);
  const prev = moods.find((m) => m.day === dayBefore) ?? null;
  const latestRun = all[all.length - 1]?.day;
  const stale = latestRun && latestRun !== cur.day;
  const who = whoIsTalking(posts);
  const lines = receiptLines(cur.receipt ?? {});
  return (
    <div className="space-y-4">
      <div className="card p-4">
        <div className="flex flex-wrap items-center gap-4">
          <div className="min-w-[200px] flex-1"><MoodBar mood={cur} /></div>
          <MoodTrend moods={moods} />
          <MoodShift prev={prev} cur={cur} />
        </div>
        <div className="mt-3 flex flex-wrap gap-1.5 text-[11.5px]" aria-label="Who's talking">
          {who.map((w) => (
            <span key={w.role} className="rounded-full border border-line2 bg-card2 px-2 py-0.5 text-ink2">
              {w.role} <span className="font-mono text-muted">{w.n}</span>
            </span>
          ))}
        </div>
        <p className="mt-3 text-[12px] text-muted">
          {stale ? `As of ${cur.day}: ` : "Latest run: "}{cur.kept} credible {cur.kept === 1 ? "voice" : "voices"} out of {fmtNum(cur.seen)} posts read.
          {lines.length > 0 && <> Dropped: {lines.map((l) => `${fmtNum(l.n)} ${l.label}`).join(", ")}.</>}
          {" "}Posts below are from the last 7 days.
        </p>
      </div>
      {byStance(posts).map((g) => (
        <div key={g.stance}>
          <h3 className={`mb-2 text-[12px] font-bold uppercase tracking-wider ${TITLE[g.stance][1]}`}>
            {TITLE[g.stance][0]} <span className="font-mono text-muted">{g.posts.length}</span>
          </h3>
          <div className="grid gap-3 md:grid-cols-2">
            {g.posts.slice(0, 6).map((p) => (
              <VoiceQuote key={p.id} post={p} side={g.stance === "skeptical" ? "neg" : "pos"} label={TITLE[g.stance][0]} />
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}
