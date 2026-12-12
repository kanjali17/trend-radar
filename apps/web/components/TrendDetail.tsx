import Link from "next/link";
import { ActionChip, VerdictBadge } from "./ui";
import { Chips, GlossaryList, WhatIsIt } from "./Cite";
import { AffectsBadge, FollowButton } from "./Follow";
import { HeatChart } from "./HeatChart";
import { GROUPS, numberSources, sourced } from "@/lib/citations";
import { fmtDate, heatColor, hostOf } from "@/lib/format";
import type { TopicDetail } from "@/lib/data";
import { BuildersThink } from "./signal/BuildersThink";

const STATUS: Record<string, string> = {
  rising: "bg-orange/15 text-orange", peaking: "bg-blue/15 text-blue", fading: "bg-grey/15 text-grey",
};
const ICON: Record<string, [string, string]> = {
  ok: ["✓", "bg-green/15 text-green"], warn: ["!", "bg-amber/15 text-amber"], false: ["✕", "bg-red/15 text-red"],
};

function Section({ title, children, id }: { title: string; children: React.ReactNode; id?: string }) {
  return (
    <section id={id} className="mt-8">
      <h2 className="sec mb-3">{title}</h2>
      {children}
    </section>
  );
}

export function TrendDetail({ d }: { d: TopicDetail }) {
  const { topic, explainer: ex } = d;
  const { ordered, num } = numberSources(d.sources);
  const s = sourced(ex, num);
  const ref = { slug: topic.slug, name: topic.name };
  const area = topic.category ?? "General";
  const glossary = ex?.glossary ?? [];
  const verdict = s.legit.length ? ex?.legit_verdict ?? "too_early" : "too_early";
  const bulls = s.takes.filter((t) => t.side === "bull");
  const bears = s.takes.filter((t) => t.side === "bear");
  const xPosts = ordered.filter((o) => o.kind === "x_post" || o.kind === "post");
  const authors = new Map<string, number>();
  for (const p of xPosts) if (p.author) authors.set(p.author, (authors.get(p.author) ?? 0) + 1);
  const events = s.timeline.map((e) => {
    const src = ordered.find((o) => o.id === e.source_id)!;
    return { t: e.date, label: e.event, url: src.url };
  });

  return (
    <article className="fade-in">
      <div className="flex flex-wrap items-center gap-2 text-xs">
        {topic.category && <span className="rounded-full bg-card2 px-2.5 py-1 font-semibold text-ink2">{topic.category}</span>}
        {topic.status && <span className={`rounded-full px-2.5 py-1 font-semibold capitalize ${STATUS[topic.status]}`}>{topic.status}</span>}
        <AffectsBadge tags={topic.interest_tags} />
      </div>
      <div className="mt-3 flex items-start justify-between gap-4">
        <div>
          <h1 className="text-[26px] font-bold leading-tight">{topic.name}</h1>
          {topic.one_liner && <p className="mt-1.5 text-sm text-muted">{topic.one_liner}</p>}
        </div>
        <div className="text-right">
          <div className="font-mono text-4xl font-bold leading-none" style={{ color: heatColor(topic.heat_score) }}>{Math.round(topic.heat_score)}</div>
          <div className="mt-1 text-[10px] tracking-widest text-muted">HEAT</div>
        </div>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-muted">
        <span>First seen {fmtDate(topic.first_seen)}</span><span>·</span>
        <span>{topic.source_count} platforms{ordered.length > 0 && ` · ${ordered.length} sources`}</span>
        <span className="ml-auto"><FollowButton slug={topic.slug} heat={topic.heat_score} legit={verdict} /></span>
      </div>

      <Section title="What is it?">
        {s.summary.length ? (
          <WhatIsIt summary={s.summary} eli5={s.eli5} num={num} glossary={glossary} topic={ref} area={area} />
        ) : (
          <p className="text-sm text-muted">No sourced summary yet. Summaries are written for the top trends once they have enough sources.</p>
        )}
      </Section>

      {ex?.action && (
        <Section title="Should I care?">
          {ex.affects && <p className="mb-3 text-sm text-ink2"><span className="text-muted">Matters to:</span> {ex.affects}<Chips ids={ex.affects_source_ids ?? []} num={num} /></p>}
          <div className="card flex flex-wrap items-center gap-4 p-4">
            <ActionChip a={ex.action} />
            <div className="min-w-0 flex-1 text-sm">
              {ex.action === "skip" ? (
                <span className="text-ink2">{ex.action_reason}<Chips ids={ex.action_source_ids ?? []} num={num} /></span>
              ) : (
                <><span className="font-semibold">{ex.action_label}</span>{ex.action_meta && <span className="text-muted"> · {ex.action_meta}</span>}</>
              )}
            </div>
            {ex.action !== "skip" && ex.action_url && (
              <a href={ex.action_url} target="_blank" rel="noopener noreferrer" className="h-9 rounded-lg bg-blue px-4 py-2 text-[13px] font-semibold text-white">
                {ex.action === "try" ? "Try it ↗" : "Read it ↗"}
              </a>
            )}
          </div>
        </Section>
      )}

      <Section title="Heat, last 30 days"><HeatChart points={d.snapshots} events={events} /></Section>

      <Section title="Is it real?">
        <div className="mb-3 flex items-center gap-3">
          <VerdictBadge v={verdict} />
          {s.legit.length > 0 && verdict !== "too_early" && ex?.legit_confidence && <span className="text-xs text-muted">{ex.legit_confidence} confidence</span>}
        </div>
        {s.legit.length === 0 ? (
          <p className="text-sm text-muted">Too early to judge: not enough primary sources yet.</p>
        ) : (
          <div className="flex flex-col gap-2">
            <div className="hidden grid-cols-[1fr_28px_1fr] gap-3 px-3.5 text-[11px] font-semibold text-faint md:grid">
              <span>What people are saying</span><span /><span>What the source shows</span>
            </div>
            {s.legit.map((r, i) => (
              <div key={i} className="grid gap-2 rounded-[10px] border border-line bg-card px-3.5 py-3 text-[13px] md:grid-cols-[1fr_28px_1fr] md:gap-3">
                <span>“{r.claim}”</span>
                <span className={`inline-flex size-[22px] items-center justify-center rounded-full text-[13px] font-extrabold ${ICON[r.status]?.[1]}`}>{ICON[r.status]?.[0]}</span>
                <span className="text-ink2">{r.finding}<Chips ids={r.source_ids} num={num} /></span>
              </div>
            ))}
          </div>
        )}
      </Section>

      <Section title="What builders think" id="voices">
        <BuildersThink moods={d.voices.moods} posts={d.voices.posts} />
      </Section>

      {s.takes.length > 0 && (
        <Section title="Key takes">
          <div className="grid gap-3 md:grid-cols-2">
            {[["Bullish", bulls, "text-green"], ["Skeptical", bears, "text-amber"]].map(([label, list, cls]) => (
              <div key={label as string}>
                <div className={`mb-2 text-xs font-bold ${cls}`}>{label as string}</div>
                <div className="flex flex-col gap-2">
                  {(list as typeof bulls).map((t, i) => {
                    const src = ordered.find((o) => o.id === t.source_id)!;
                    return (
                      <div key={i} className="card p-3 text-[13px]">
                        <p className="text-ink2">“{t.text}”<Chips ids={[t.source_id]} num={num} /></p>
                        <div className="mt-2 flex items-center gap-2 text-[11.5px] text-muted">
                          <span className="font-semibold text-ink">{t.author}</span>{t.role && <span>· {t.role}</span>}
                          <a href={src.url} target="_blank" rel="noopener noreferrer" className="ml-auto text-[#8fb2ff]">Open post ↗</a>
                        </div>
                      </div>
                    );
                  })}
                  {(list as typeof bulls).length === 0 && <p className="text-xs text-muted">None found.</p>}
                </div>
              </div>
            ))}
          </div>
          {authors.size > 0 && (
            <div className="mt-4">
              <div className="mb-1.5 text-[11px] font-semibold text-faint">Who&apos;s talking</div>
              <div className="flex h-2 overflow-hidden rounded-full bg-line">
                <div className="bg-green" style={{ width: `${(bulls.length / Math.max(1, s.takes.length)) * 100}%` }} />
                <div className="bg-amber" style={{ width: `${(bears.length / Math.max(1, s.takes.length)) * 100}%` }} />
              </div>
              <div className="mt-1.5 text-[11px] text-muted">{bulls.length} bullish · {bears.length} skeptical · {authors.size} {authors.size === 1 ? "person" : "people"}</div>
            </div>
          )}
        </Section>
      )}

      <Section title="Sources" id="sources">
        {ordered.length === 0 ? <p className="text-sm text-muted">Sources are attached when the explainer is generated.</p> : GROUPS.map((g) => {
          const list = ordered.filter((o) => o.kind === g.kind);
          if (!list.length) return null;
          return (
            <div key={g.kind} className="mb-4">
              <div className="mb-1.5 text-xs font-semibold text-muted">{g.label}</div>
              {list.map((o) => (
                <div id={`src-${o.id}`} key={o.id} data-title={o.title ?? hostOf(o.url)}
                  data-meta={[o.site ?? hostOf(o.url), o.published_at && fmtDate(o.published_at), o.engagement].filter(Boolean).join(" · ")}
                  data-url={o.url} className="flex items-center gap-3 rounded-lg px-3 py-2 text-[13.5px] hover:bg-card">
                  <span className="inline-flex h-[18px] min-w-5 items-center justify-center rounded-[5px] bg-[#1d2c55] px-1.5 text-[11px] font-bold text-[#8fb2ff]">{num[o.id]}</span>
                  <span className="min-w-0 flex-1">
                    <span className="font-semibold">{o.title ?? hostOf(o.url)}</span>
                    <span className="block text-xs text-muted md:ml-2 md:inline">{o.site ?? hostOf(o.url)}{o.published_at && ` · ${fmtDate(o.published_at)}`}{o.engagement && ` · ${o.engagement}`}</span>
                    {!o.available && <span className="ml-2 text-xs text-amber">Post no longer available (captured {fmtDate(o.captured_at)})</span>}
                  </span>
                  <a href={o.url} target="_blank" rel="noopener noreferrer" className="shrink-0 text-[13px] text-[#8fb2ff]">Open ↗</a>
                </div>
              ))}
            </div>
          );
        })}
      </Section>

      {s.timeline.length > 0 && (
        <Section title="Timeline">
          <ol className="relative ml-2 border-l border-line2 pl-5">
            {s.timeline.map((e, i) => {
              const src = ordered.find((o) => o.id === e.source_id)!;
              return (
                <li key={i} className="relative mb-3 text-[13px]">
                  <span className="absolute -left-[25px] top-1.5 size-2.5 rounded-full bg-blue" />
                  <span className="font-mono text-xs text-muted">{fmtDate(e.date)}</span>
                  <a href={src.url} target="_blank" rel="noopener noreferrer" className="ml-2 text-ink2 hover:text-white">{e.event} ↗</a>
                </li>
              );
            })}
          </ol>
        </Section>
      )}

      {glossary.length > 0 && <Section title="Glossary"><GlossaryList glossary={glossary} topic={ref} area={area} num={num} /></Section>}

      {(d.related.length > 0 || d.breakouts.length > 0) && (
        <Section title="Related">
          <div className="flex flex-wrap gap-2">
            {d.related.map((r) => (
              <Link key={r.id} href={`/t/${r.slug}`} className="rounded-full border border-line2 px-3 py-1.5 text-[13px] text-ink2 hover:border-blue">
                {r.name} <span className="font-mono text-xs" style={{ color: heatColor(r.heat_score) }}>{Math.round(r.heat_score)}</span>
              </Link>
            ))}
            {d.breakouts.map((b) => (
              <Link key={b.id} href={`/b/${b.id}`} className="rounded-full border border-orange/40 px-3 py-1.5 text-[13px] text-orange">⚡ @{b.author}</Link>
            ))}
          </div>
        </Section>
      )}
    </article>
  );
}
