import Link from "next/link";
import { VerdictBadge } from "./ui";
import { Chips } from "./Cite";
import { fmtDate, hostOf } from "@/lib/format";
import { stripInlineCites } from "@/lib/citations";
import { TimeAgo } from "./TimeAgo";
import type { BreakoutDetail } from "@/lib/data";
import { audienceLine, engagementLine, handleOf, postLinks, siteName } from "@/lib/posts";
import { breakoutBadge } from "@/lib/question";

const ICON: Record<string, [string, string]> = {
  ok: ["✓", "bg-green/15 text-green"], warn: ["!", "bg-amber/15 text-amber"], false: ["✕", "bg-red/15 text-red"],
};

export function BreakoutDetailView({ d }: { d: BreakoutDetail }) {
  const { breakout: b } = d;
  const it = b.item;
  const num: Record<number, number> = {};
  d.sources.forEach((s, i) => (num[s.id] = i + 1));
  const rows = (b.claim_rows ?? []).filter((r) => r.source_ids?.length && r.source_ids.every((id) => num[id]));
  const verdict = breakoutBadge(rows.length ? b.verdict ?? "unverified" : "unverified", it);
  // hourly_engagement holds running totals, one per hourly run; plot the gain per hour (last 12 hours).
  const totals = b.hourly_engagement ?? [];
  const bars = totals.slice(1).map((v, i) => Math.max(0, v - totals[i])).slice(-12);
  const max = Math.max(1, ...bars);
  const handle = handleOf(it);
  const aud = audienceLine(it);
  const context = parseContext(b.context, num);
  const deleted = d.sources.some((s) => (s.kind === "x_post" || s.kind === "post") && !s.available && s.url === it.url);

  return (
    <article className="reading fade-in">
      <div className="sec text-orange">Breakout post</div>
      <div className="card mt-3 bg-card p-5">
        <div className="flex flex-wrap items-center gap-3">
          <span className="inline-flex size-10 items-center justify-center rounded-full bg-orange/20 font-extrabold text-orange">{handle.replace(/^@/, "").slice(0, 2).toUpperCase()}</span>
          <div>
            <div className="text-[15px] font-bold">{handle} <span className="text-[13px] font-normal text-muted">· <TimeAgo iso={it.posted_at} /></span></div>
            <div className="text-xs text-muted">{aud.text}{aud.small && <span className="font-bold text-amber"> · {aud.tag}</span>}</div>
          </div>
          <a href={it.url} target="_blank" rel="noopener noreferrer" className="ml-auto h-9 rounded-lg bg-ink px-4 py-2 text-[13px] font-semibold text-bg">Open on {siteName(it)} ↗</a>
        </div>
        {deleted ? (
          <p className="mt-4 text-sm text-amber">Post no longer available (captured {fmtDate(b.detected_at)})</p>
        ) : (
          <>
            <p className="mt-4 whitespace-pre-line text-[17px] leading-relaxed">
              {it.source === "hn" ? it.title : (it.body ?? it.title ?? "").split("\n").filter((l) => !/^https?:\/\//.test(l.trim())).join("\n")}
            </p>
            {postLinks(it).length > 0 && (
              <div className="mt-2 flex flex-wrap gap-2">
                {postLinks(it).map((u) => (
                  <a key={u} href={u} target="_blank" rel="noopener noreferrer" className="truncate rounded-md bg-card2 px-2 py-1 text-[12px] text-blue hover:underline">{hostOf(u)} ↗</a>
                ))}
              </div>
            )}
          </>
        )}
        <div className="mt-3 text-[12.5px] text-muted">{engagementLine(it)}</div>
      </div>

      <section className="mt-8">
        <h2 className="sec mb-3">Claim check</h2>
        <div className="mb-3 flex flex-wrap items-center gap-3"><VerdictBadge v={verdict} /></div>
        {verdict === "question" ? (
          <p className="text-sm text-muted">A question, not a claim, so there is nothing to check. The answers are in the thread on {siteName(it)}.</p>
        ) : rows.length === 0 ? (
          <p className="text-sm text-muted">Unverified: no proof or paper linked{b.claim_summary ? <>. The claim: “{b.claim_summary}”<Chips ids={b.claim_summary_source_ids ?? []} num={num} /></> : "."}</p>
        ) : (
          <div className="flex flex-col gap-2">
            {rows.map((r, i) => (
              <div key={i} className="grid gap-2 rounded-[10px] border border-line bg-card px-3.5 py-3 text-[13px] md:grid-cols-[1fr_28px_1fr] md:gap-3">
                <span>“{r.claim}”</span>
                <span className={`inline-flex size-[22px] items-center justify-center rounded-full text-[13px] font-extrabold ${ICON[r.status]?.[1]}`}>{ICON[r.status]?.[0]}</span>
                <span className="text-ink2">{r.finding}<Chips ids={r.source_ids} num={num} /></span>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="mt-8 flex flex-wrap items-end justify-between gap-6">
        <div>
          <h2 className="sec">Why it&apos;s breaking out</h2>
          <div className="mt-2 text-3xl font-extrabold text-orange">{Math.round(b.breakout_ratio)}x <span className="text-sm font-medium text-grey" title="Engagement in the first 6 hours compared with what this account usually gets">their usual reach</span></div>
        </div>
        {bars.length > 1 && (
          <div className="flex h-[70px] w-[320px] items-end gap-1.5" title="Engagement gained per hour">
            {bars.map((v, i) => (
              <span key={i} className="flex-1 rounded-t-[3px]" style={{ height: `${(v / max) * 100}%`, background: "linear-gradient(#ff8a3d,#993719)" }} />
            ))}
          </div>
        )}
      </section>

      {d.sources.length > 0 && (
        <section className="mt-8">
          <h2 className="sec mb-3">Sources</h2>
          {d.sources.map((s) => (
            <div id={`src-${s.id}`} key={s.id} data-title={s.title ?? hostOf(s.url)}
              data-meta={[s.site ?? hostOf(s.url), s.published_at && fmtDate(s.published_at)].filter(Boolean).join(" · ")}
              data-url={s.url} className="flex flex-wrap items-center gap-3 rounded-lg px-3 py-2 text-[13.5px] hover:bg-card">
              <span className="inline-flex h-[18px] min-w-5 items-center justify-center rounded-[5px] bg-blue/10 px-1.5 text-[11px] font-bold text-blue">{num[s.id]}</span>
              <span className="min-w-0 flex-1"><span className="font-semibold">{s.title ?? hostOf(s.url)}</span>
                <span className="block text-xs text-muted md:ml-2 md:inline">{s.site ?? hostOf(s.url)}{s.published_at && ` · ${fmtDate(s.published_at)}`}</span></span>
              <a href={s.url} target="_blank" rel="noopener noreferrer" className="text-[13px] text-blue">Open ↗</a>
            </div>
          ))}
        </section>
      )}

      {(context || d.topic) && (
        <section className="mt-8">
          <h2 className="sec mb-3">Context</h2>
          {context && <p className="text-[14px] leading-relaxed text-ink2">{context.text}<Chips ids={context.source_ids} num={num} /></p>}
          {d.topic && <Link href={`/t/${d.topic.slug}`} className="mt-3 inline-block text-sm text-blue">Related trend: {d.topic.name} →</Link>}
        </section>
      )}
    </article>
  );
}

/** context is stored as JSON {text, source_ids}; unsourced context is not shown. */
function parseContext(raw: string | null, num: Record<number, number>) {
  if (!raw) return null;
  try {
    const c = JSON.parse(raw) as { text?: string; source_ids?: number[] };
    const text = c.text ? stripInlineCites(c.text) : "";
    if (text && c.source_ids?.length && c.source_ids.every((id) => num[id])) return { text, source_ids: c.source_ids };
  } catch {}
  return null;
}
