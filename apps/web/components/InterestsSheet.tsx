"use client";
import { useEffect, useRef } from "react";
import { INTERESTS } from "@/lib/types";
import { EMPTY, KEYS, useLocal } from "@/lib/local";

const LABELS: Record<string, string> = {
  python: "Python", "llm-apps": "LLM apps", "computer-vision": "Computer vision", robotics: "Robotics",
  mobile: "Mobile", infra: "Infra & GPUs", startups: "Startups", research: "Research papers", policy: "Policy & safety",
};

export function InterestsSheet({ onClose }: { onClose: () => void }) {
  const [interests, setInterests] = useLocal<string[]>(KEYS.interests, EMPTY);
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
  const toggle = (i: string) =>
    setInterests((prev) => (prev.includes(i) ? prev.filter((x) => x !== i) : [...prev, i]));
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/60 md:items-center" onClick={onClose}>
      <div className="card fade-in w-full max-w-md rounded-b-none p-6 md:rounded-b-xl" onClick={(e) => e.stopPropagation()}
        role="dialog" aria-label="Interests">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-bold">Your interests</h2>
          <button onClick={onClose} className="text-muted hover:text-ink" aria-label="Close">✕</button>
        </div>
        <p className="mt-1 text-sm text-muted">Pick what you work on. Matching trends get “Affects you” and show up under For you.</p>
        <div className="mt-5 flex flex-wrap gap-2">
          {INTERESTS.map((i) => {
            const on = interests.includes(i);
            return (
              <button key={i} onClick={() => toggle(i)} aria-pressed={on}
                className={`h-9 rounded-full border px-4 text-[13px] ${on ? "border-blue bg-blue font-semibold text-white" : "border-line2 bg-card text-grey hover:border-blue/60"}`}>
                {LABELS[i]}
              </button>
            );
          })}
        </div>
        <button ref={done} onClick={onClose} className="mt-6 h-10 w-full rounded-lg bg-blue text-sm font-semibold text-white">Done</button>
        <p className="mt-3 text-center text-[11px] text-faint">Saved in this browser only.</p>
      </div>
    </div>
  );
}
