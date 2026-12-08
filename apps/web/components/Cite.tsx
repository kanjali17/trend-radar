"use client";
import { useState } from "react";
import type { Cited, GlossaryTerm } from "@/lib/types";
import { KEYS, useLocal, type Concept } from "@/lib/local";

const NO_CONCEPTS: Record<string, Concept> = {};

export function CiteChip({ n, sourceId }: { n: number; sourceId: number }) {
  return (
    <button
      onClick={() => {
        const el = document.getElementById(`src-${sourceId}`);
        if (!el) return;
        el.scrollIntoView({ behavior: "smooth", block: "center" });
        el.classList.remove("flash");
        void el.offsetWidth;
        el.classList.add("flash");
      }}
      className="ml-1 inline-flex h-[18px] min-w-5 items-center justify-center rounded-[5px] bg-[#1d2c55] px-1.5 align-[2px] text-[11px] font-bold text-[#8fb2ff] hover:bg-[#28407a]"
      aria-label={`Source ${n}`}
    >
      {n}
    </button>
  );
}

export function Chips({ ids, num }: { ids: number[]; num: Record<number, number> }) {
  return <>{ids.filter((id) => num[id]).map((id) => <CiteChip key={id} n={num[id]} sourceId={id} />)}</>;
}

function Term({ g, topic, area }: { g: GlossaryTerm; topic: { slug: string; name: string }; area: string }) {
  const [open, setOpen] = useState(false);
  const [, setConcepts] = useLocal<Record<string, Concept>>(KEYS.concepts, NO_CONCEPTS);
  return (
    <span className="relative">
      <button
        className="border-b border-dashed border-blue/70 text-ink hover:text-white"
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
                trends: trends.some((t) => t.slug === topic.slug) ? trends : [...trends, topic],
                openedAt: existing?.openedAt ?? new Date().toISOString(),
              },
            };
          });
        }}
      >
        {g.term}
      </button>
      {open && (
        <span className="absolute left-0 top-full z-30 mt-1 block w-72 rounded-lg border border-line2 bg-panel p-3 text-xs leading-relaxed text-ink2 shadow-xl">
          <b className="text-ink">{g.term}</b>: {g.definition}
          <span className="mt-1 block text-[10.5px] text-green">Saved to My concepts</span>
        </span>
      )}
    </span>
  );
}

/** Text with glossary terms turned into popovers (first mention only). */
function WithTerms({ text, glossary, topic, area, used }: {
  text: string; glossary: GlossaryTerm[]; topic: { slug: string; name: string }; area: string; used: Set<string>;
}) {
  const parts: React.ReactNode[] = [];
  let rest = text;
  let k = 0;
  for (const g of glossary) {
    if (used.has(g.term.toLowerCase())) continue;
    const idx = rest.toLowerCase().indexOf(g.term.toLowerCase());
    if (idx < 0) continue;
    used.add(g.term.toLowerCase());
    parts.push(rest.slice(0, idx));
    parts.push(<Term key={k++} g={{ ...g, term: rest.slice(idx, idx + g.term.length) }} topic={topic} area={area} />);
    rest = rest.slice(idx + g.term.length);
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

export function GlossaryList({ glossary, topic, area }: { glossary: GlossaryTerm[]; topic: { slug: string; name: string }; area: string }) {
  return (
    <dl className="grid gap-2 sm:grid-cols-2">
      {glossary.map((g) => (
        <div key={g.term} className="rounded-lg border border-line bg-card p-3 text-[13px]">
          <dt className="font-semibold"><Term g={g} topic={topic} area={area} /></dt>
          <dd className="mt-1 text-muted">{g.definition}</dd>
        </div>
      ))}
    </dl>
  );
}
