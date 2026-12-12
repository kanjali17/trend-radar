"use client";
import Link from "next/link";
import { KEYS, useLocal, type Concept } from "@/lib/local";

const NONE: Record<string, Concept> = {};

export function ConceptsView() {
  const [concepts, setConcepts, hydrated] = useLocal<Record<string, Concept>>(KEYS.concepts, NONE);
  const list = Object.values(concepts);
  const areas = [...new Set(list.map((c) => c.area))].sort();
  return (
    <div className="mx-auto max-w-[1000px] px-4 py-8 md:px-8">
      <h1 className="text-2xl font-bold">My concepts</h1>
      <p className="mt-1 text-sm text-muted">Glossary terms you&apos;ve opened on trend pages, grouped by area. Saved in this browser.</p>
      {!hydrated ? (
        <div className="skeleton mt-6 h-32" />
      ) : list.length === 0 ? (
        <div className="card mt-6 px-6 py-12 text-center text-sm text-muted">
          <h2 className="text-xl font-bold text-ink">Start with one term</h2>
          <p className="mt-2 mb-6">Open an underlined term in a story or the morning study deck to save its definition.</p>
          <Link href="/#study" className="read">Browse today’s edition →</Link>
        </div>
      ) : (
        areas.map((area) => (
          <section key={area} className="mt-8">
            <h2 className="sec mb-3">{area}</h2>
            <div className="grid gap-3 md:grid-cols-2">
              {list.filter((c) => c.area === area).sort((a, b) => a.term.localeCompare(b.term)).map((c) => (
                <div key={c.term} className="card fade-in p-4">
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="font-semibold">{c.term}</h3>
                    <button className="size-8 text-sm text-faint hover:text-red" aria-label={`Remove ${c.term}`}
                      onClick={() => setConcepts((p) => { const n = { ...p }; delete n[c.term.toLowerCase()]; return n; })}>✕</button>
                  </div>
                  <p className="mt-1.5 text-[13px] leading-relaxed text-ink2">{c.definition}</p>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {c.trends.map((t) => (
                      <Link key={t.slug} href={`/t/${t.slug}`} className="rounded-full border border-line2 px-2.5 py-0.5 text-[11.5px] text-muted hover:border-blue hover:text-ink2">{t.name}</Link>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </section>
        ))
      )}
    </div>
  );
}
