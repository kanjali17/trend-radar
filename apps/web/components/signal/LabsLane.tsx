"use client";
import { useState } from "react";
import { KEYS, useLocal, useNow } from "@/lib/local";
import { companyCounts, forCompanies, labText, type LabPost } from "@/lib/labs";
import { fmtNum, timeAgo } from "@/lib/format";

const NONE: string[] = [];
const SHOWN = 4;

/** Official announcements from big tech and AI companies, filtered to the reader's companies. */
export function LabsLane({ posts }: { posts: LabPost[] }) {
  const now = useNow();
  const [picked, setPicked] = useLocal<string[]>(KEYS.companies, NONE);
  const [all, setAll] = useState(false);
  if (!posts.length) return null;
  const counts = companyCounts(posts);
  const live = new Set(counts.map((c) => c.company));
  const mine = picked.filter((c) => live.has(c));
  const list = forCompanies(posts, mine);
  const shown = all ? list : list.slice(0, SHOWN);
  const toggle = (c: string) => setPicked((prev) => (prev.includes(c) ? prev.filter((x) => x !== c) : [...prev, c]));

  return (
    <section aria-labelledby="labs" className="card fade-in mt-5 p-4 md:p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="labs" className="text-[15px] font-bold">From the labs</h2>
        <p className="text-[12px] text-muted">Official posts from the companies themselves, last 48 hours</p>
      </div>
      <div className="no-scrollbar mt-3 flex gap-1.5 overflow-x-auto pb-1" role="group" aria-label="Your companies">
        <button type="button" onClick={() => setPicked(NONE)} aria-pressed={!mine.length}
          className={`shrink-0 rounded-full border px-3 py-1 text-[12px] font-semibold ${!mine.length ? "border-blue bg-blue/15 text-white" : "border-line2 text-muted hover:text-ink2"}`}>
          All
        </button>
        {counts.map(({ company, n }) => {
          const on = mine.includes(company);
          return (
            <button key={company} type="button" onClick={() => toggle(company)} aria-pressed={on}
              className={`shrink-0 rounded-full border px-3 py-1 text-[12px] font-semibold ${on ? "border-blue bg-blue/15 text-white" : "border-line2 text-muted hover:text-ink2"}`}>
              {company} <span className="font-mono text-faint">{n}</span>
            </button>
          );
        })}
      </div>
      {mine.length > 0 && <p className="mt-1 text-[11px] text-faint">Saved on this device. Tap a company again to drop it.</p>}

      {list.length ? (
        <ul className="mt-3 divide-y divide-line">
          {shown.map((p) => (
            <li key={p.external_id} className="py-3">
              <div className="flex items-center gap-2 text-[12px]">
                <span className="rounded-md bg-card2 px-1.5 py-0.5 font-semibold text-ink2">{p.company}</span>
                <span className="text-faint">@{p.handle}</span>
                {p.posted_at && now && <span className="text-faint">· {timeAgo(p.posted_at, now)}</span>}
              </div>
              <p className="mt-1.5 line-clamp-4 whitespace-pre-line text-[14px] leading-relaxed text-ink2">{labText(p.text)}</p>
              <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-faint">
                <span className="font-mono">♥ {fmtNum(p.likes ?? 0)} · ⇄ {fmtNum(p.reposts ?? 0)}</span>
                <a href={p.url} target="_blank" rel="noopener noreferrer" className="font-semibold text-[#8fb2ff] hover:text-white">
                  Open on X ↗
                </a>
                {(p.links ?? []).slice(0, 1).map((u) => (
                  <a key={u} href={u} target="_blank" rel="noopener noreferrer" className="max-w-[260px] truncate hover:text-ink2">
                    {u.replace(/^https?:\/\/(www\.)?/, "")} ↗
                  </a>
                ))}
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-3 text-[13px] text-muted">Nothing from your companies in the last two days.</p>
      )}
      {list.length > SHOWN && (
        <button type="button" onClick={() => setAll((v) => !v)} className="mt-1 text-[13px] font-semibold text-[#8fb2ff] hover:text-white">
          {all ? "Show fewer" : `Show all ${list.length}`}
        </button>
      )}
    </section>
  );
}
