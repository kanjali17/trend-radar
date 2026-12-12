"use client";
import { useEffect, useRef } from "react";
import { INTERESTS } from "@/lib/types";
import { EMPTY, KEYS, useLocal } from "@/lib/local";
import { SavedWhere } from "./Account";

const LABELS: Record<string, string> = {
  python: "Python", "llm-apps": "LLM apps", "computer-vision": "Computer vision", robotics: "Robotics",
  mobile: "Mobile", infra: "Infra & GPUs", startups: "Startups", research: "Research papers", policy: "Policy & safety",
};

/** Interest toggle chips, saved straight to localStorage. With `max`, unpicked chips lock at the limit. */
export function InterestChips({ max }: { max?: number }) {
  const [interests, setInterests] = useLocal<string[]>(KEYS.interests, EMPTY);
  const full = max != null && interests.length >= max;
  const toggle = (i: string) =>
    setInterests((prev) => (prev.includes(i) ? prev.filter((x) => x !== i) : max != null && prev.length >= max ? prev : [...prev, i]));
  return (
    <div className="flex flex-wrap gap-2" role="group" aria-label="Interests">
      {INTERESTS.map((i) => {
        const on = interests.includes(i);
        const locked = full && !on;
        return (
          <button key={i} onClick={() => toggle(i)} aria-pressed={on} aria-disabled={locked || undefined}
            className={`h-9 rounded-full border px-4 text-[13px] ${on ? "border-blue bg-blue font-semibold text-white" : locked ? "cursor-not-allowed border-line bg-card text-faint" : "border-line2 bg-card text-grey hover:border-blue/60"}`}>
            {LABELS[i]}
          </button>
        );
      })}
    </div>
  );
}

export function InterestsSheet({ onClose }: { onClose: () => void }) {
  const done = useRef<HTMLButtonElement>(null);
  const close = useRef(onClose);
  useEffect(() => { close.current = onClose; });
  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null;
    done.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close.current();
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); prev?.focus?.(); };
  }, []);
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/60 md:items-center" onClick={onClose}>
      <div className="card fade-in w-full max-w-md rounded-b-none p-6 md:rounded-b-xl" onClick={(e) => e.stopPropagation()}
        role="dialog" aria-label="Interests">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-bold">Your interests</h2>
          <button onClick={onClose} className="text-muted hover:text-ink" aria-label="Close">✕</button>
        </div>
        <p className="mt-1 text-sm text-muted">Pick what you work on. Matching trends get “Affects you” and show up under For you.</p>
        <div className="mt-5"><InterestChips /></div>
        <button ref={done} onClick={onClose} className="mt-6 h-10 w-full rounded-lg bg-blue text-sm font-semibold text-white">Done</button>
        <p className="mt-3 text-center text-[11px] text-faint"><SavedWhere /></p>
      </div>
    </div>
  );
}
