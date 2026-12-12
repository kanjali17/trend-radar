"use client";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type { Cited, GlossaryTerm } from "@/lib/types";
import { KEYS, useLocal, type Concept } from "@/lib/local";

const NO_CONCEPTS: Record<string, Concept> = {};

/** Desktop: scroll to the numbered source and flash it. Mobile: open it in a bottom sheet. */
export function CiteChip({ n, sourceId }: { n: number; sourceId: number }) {
  const [sheet, setSheet] = useState<{ title: string; meta: string; url: string } | null>(null);
  return (
    <>
      <button
        onClick={() => {
          const el = document.getElementById(`src-${sourceId}`);
          if (!el) return;
          if (window.matchMedia("(max-width: 767px)").matches) {
            const { title = "Source", meta = "", url = "" } = el.dataset;
            setSheet({ title, meta, url });
            return;
          }
          el.scrollIntoView({ behavior: "smooth", block: "center" });
          el.classList.remove("flash");
          void el.offsetWidth;
          el.classList.add("flash");
        }}
        className="ml-1 inline-flex h-6 min-w-6 items-center justify-center rounded-[5px] bg-blue/10 px-1.5 align-[2px] text-[11px] font-bold text-blue hover:bg-blue/20"
        aria-label={`Source ${n}`}
      >
        {n}
      </button>
      {sheet && createPortal(<SourceSheet n={n} {...sheet} onClose={() => setSheet(null)} />, document.body)}
    </>
  );
}

function SourceSheet({ n, title, meta, url, onClose }: { n: number; title: string; meta: string; url: string; onClose: () => void }) {
  const close = useRef(onClose);
  useEffect(() => { close.current = onClose; });
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if(e.key === "Escape"){e.stopPropagation();close.current();} };
    document.addEventListener("keydown", onKey, true);
    return () => document.removeEventListener("keydown", onKey, true);
  }, []);
  return (
    <div className="fixed inset-0 z-[60] flex items-end bg-black/60" onClick={onClose}>
      <div role="dialog" aria-label={`Source ${n}`} onClick={(e) => e.stopPropagation()}
        className="sheet-up w-full rounded-t-2xl border-t border-line2 bg-panel p-5 pb-8">
        <div className="mx-auto mb-4 h-1 w-10 rounded-full bg-line2" />
        <div className="text-[11px] font-bold tracking-widest text-faint">SOURCE {n}</div>
        <div className="mt-1 text-[15px] font-semibold leading-snug">{title}</div>
        {meta && <div className="mt-1 text-xs text-muted">{meta}</div>}
        {url && (
          <a href={url} target="_blank" rel="noopener noreferrer"
            className="mt-4 flex h-11 items-center justify-center rounded-lg bg-blue text-sm font-semibold text-white">Open source ↗</a>
        )}
      </div>
    </div>
  );
}

export function Chips({ ids, num }: { ids: number[]; num: Record<number, number> }) {
  return <>{ids.filter((id) => num[id]).map((id) => <CiteChip key={id} n={num[id]} sourceId={id} />)}</>;
}

export function Term({ g, label, topic, area, inline }: { inline?: boolean; g: GlossaryTerm; label?: string; topic: { slug: string; name: string }; area: string }) {
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    const onDown = (e: MouseEvent) => { if (!wrap.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onDown);
    return () => { document.removeEventListener("keydown", onKey); document.removeEventListener("mousedown", onDown); };
  }, [open]);
  const [, setConcepts] = useLocal<Record<string, Concept>>(KEYS.concepts, NO_CONCEPTS);
  return (
    <span className="relative" ref={wrap}>
      <button
        aria-expanded={open}
        className="border-b border-dashed border-blue/70 text-ink hover:text-blue"
        onClick={() => {
          setOpen((o) => !o);
          setConcepts((prev) => {
            const key = g.term.toLowerCase();
            const existing = prev[key];
            const trends = existing?.trends ?? [];
            return {
              ...prev,
              [key]: {
                term: g.term, definition: g.definition, area,
                trends: trends.some((t) => t.slug === topic.slug) ? trends : [...trends, {slug:topic.slug,name:topic.name}],
                openedAt: existing?.openedAt ?? new Date().toISOString(),
              },
            };
          });
        }}
      >
        {label ?? g.term}
      </button>
      {open && (
        <span role="tooltip" className={inline ? "block mt-3 text-sm leading-relaxed" : "fade-in fixed inset-x-4 bottom-6 z-50 mx-auto block max-w-md rounded-lg border border-line2 bg-panel p-3 text-xs leading-relaxed text-ink2 shadow-xl"}>
          <b className="text-ink">{g.term}</b>: {g.definition}
          <span className="mt-1 block text-[10.5px] text-green">Saved to My concepts</span>
        </span>
      )}
    </span>
  );
}

const bare = (term: string) => term.replace(/\s*\([^)]*\)\s*$/, "").trim();

/** Text with glossary terms turned into popovers (first mention only, earliest position first). */
function WithTerms({ text, glossary, topic, area, used }: {
  text: string; glossary: GlossaryTerm[]; topic: { slug: string; name: string }; area: string; used: Set<string>;
}) {
  const parts: React.ReactNode[] = [];
  let rest = text;
  let k = 0;
  for (;;) {
    const lower = rest.toLowerCase();
    let best: { g: GlossaryTerm; idx: number } | null = null;
    for (const g of glossary) {
      const key = bare(g.term).toLowerCase();       // "ASR (Automatic Speech Recognition)" matches "ASR"
      if (!key || used.has(key)) continue;
      const idx = lower.indexOf(key);
      if (idx < 0) continue;
      if (!best || idx < best.idx || (idx === best.idx && key.length > bare(best.g.term).length)) best = { g, idx };
    }
    if (!best) break;
    const { g, idx } = best;
    const len = bare(g.term).length;
    used.add(bare(g.term).toLowerCase());
    parts.push(rest.slice(0, idx));
    parts.push(<Term key={k++} g={g} label={rest.slice(idx, idx + len)} topic={topic} area={area} />);
    rest = rest.slice(idx + len);
  }
  parts.push(rest);
  return <>{parts}</>;
}

export function CitedParagraph({ items, num, glossary, topic, area }: {
  items: Cited[]; num: Record<number, number>; glossary: GlossaryTerm[]; topic: { slug: string; name: string }; area: string;
}) {
  const used = new Set<string>();
  return (
    <p className="text-[15px] leading-7 text-ink2">
      {items.map((c, i) => (
        <span key={i}>
          <WithTerms text={c.text} glossary={glossary} topic={topic} area={area} used={used} />
          <Chips ids={c.source_ids} num={num} />{" "}
        </span>
      ))}
    </p>
  );
}

export function WhatIsIt(props: {
  summary: Cited[]; eli5: Cited[]; num: Record<number, number>; glossary: GlossaryTerm[];
  topic: { slug: string; name: string }; area: string;
}) {
  const [simple, setSimple] = useState(false);
  const items = simple && props.eli5.length ? props.eli5 : props.summary;
  return (
    <div>
      <CitedParagraph items={items} num={props.num} glossary={props.glossary} topic={props.topic} area={props.area} />
      {props.eli5.length > 0 && (
        <label className="mt-3 inline-flex cursor-pointer items-center gap-2 text-[13px] text-muted">
          <input type="checkbox" checked={simple} onChange={(e) => setSimple(e.target.checked)} className="accent-blue" />
          Explain like I&apos;m new
        </label>
      )}
    </div>
  );
}

export function GlossaryList({ glossary, topic, area, num }: { glossary: GlossaryTerm[]; topic: { slug: string; name: string }; area: string; num: Record<number, number> }) {
  return (
    <dl className="grid gap-2 sm:grid-cols-2">
      {glossary.map((g) => (
        <div key={g.term} className="rounded-lg border border-line bg-card p-3 text-[13px]">
          <dt className="font-semibold"><Term g={g} topic={topic} area={area} /></dt>
          <dd className="mt-1 text-muted">{g.definition}<Chips ids={g.source_ids ?? []} num={num} /></dd>
        </div>
      ))}
    </dl>
  );
}
