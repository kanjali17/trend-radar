"use client";

import Link from "next/link";
import { useState } from "react";
import { hostOf } from "@/lib/format";
import type { TopicCard } from "@/lib/types";
import { Term } from "./Cite";

export function StudyDeck({ topics }: { topics: TopicCard[] }) {
  const [index, setIndex] = useState(0);
  const t = topics[index];
  if (!topics.length) return null;
  return (
    <section id="study" aria-label="Morning study" className="study">
      <div className="sec">
        Morning study · {t ? index + 1 : topics.length}/{topics.length}
      </div>
      <div aria-live="polite">
        {t ? (
          <div key={t.slug}>
            <h3>
              <Link href={`/t/${t.slug}`}>{t.name} ↗</Link>
            </h3>
            {t.lesson && (
              <>
                <p>Reveal the definition and save it to My concepts.</p>
                <Term
                  inline
                  g={t.lesson.term}
                  label={t.lesson.term.term}
                  topic={t}
                  area={t.category ?? "General"}
                />
                <div className="byline">
                  {t.lesson.sources.map((s) => (
                    <a key={s.id} href={s.url} target="_blank" rel="noopener noreferrer">
                      {hostOf(s.url)} ↗
                    </a>
                  ))}
                </div>
              </>
            )}
          </div>
        ) : (
          <h3>
            <Link href="/concepts">Review my concepts →</Link>
          </h3>
        )}
      </div>
      <div className="flex justify-between mt-3 text-sm font-semibold">
        <button disabled={!index} className="disabled:opacity-40" onClick={() => setIndex(index - 1)}>
          ← Back
        </button>
        <button onClick={() => setIndex(t ? index + 1 : 0)}>
          {!t ? "Restart" : index + 1 === topics.length ? "Finish" : "Next →"}
        </button>
      </div>
    </section>
  );
}
