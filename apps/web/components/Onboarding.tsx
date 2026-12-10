"use client";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { InterestChips } from "./InterestsSheet";
import { EMPTY, KEYS, useLocal, useStorageAvailable } from "@/lib/local";

const MAX_PICKS = 3;
const STEPS = [
  { target: "heat", title: "Heat", text: "0 to 100: how fast discussion is growing compared with its usual level, across sources." },
  { target: "verdict", title: "Is it real?", text: "The verdict compares the hype with the primary sources. “Too early” means there aren't enough sources yet." },
  { target: "action", title: "Should I care?", text: "One action per trend: Try it, Read it, or Skip it, with the reason." },
] as const;

type Stage = "pick" | 0 | 1 | 2 | "done";

/**
 * First-run welcome: pick up to 3 interests, then a 3-step tour of heat, verdict and action.
 * Shown once, only to people with no interests or follows yet, and only when localStorage works.
 * Nothing renders on the server, and nothing covers the page (no backdrop), so crawlers and
 * screenshots see the normal radar.
 */
export function Onboarding() {
  const storageOk = useStorageAvailable();
  const [onboarded, setOnboarded] = useLocal<string | null>(KEYS.onboarded, null);
  const [interests] = useLocal<string[]>(KEYS.interests, EMPTY);
  const [follows] = useLocal<string[]>(KEYS.follows, EMPTY);
  const [stage, setStage] = useState<Stage | null>(null);
  // Decide once, after hydration: picking interests during the welcome must not hide it.
  if (stage === null && storageOk) {
    setStage(!onboarded && interests.length === 0 && follows.length === 0 ? "pick" : "done");
  }

  const finish = () => {
    setOnboarded("done");
    setStage("done");
  };

  if (stage === "pick") return <Welcome picked={interests.length} onNext={() => setStage(0)} onSkip={finish} />;
  if (typeof stage === "number") {
    return createPortal(
      <TourStep step={stage} onNext={() => (stage < STEPS.length - 1 ? setStage((stage + 1) as Stage) : finish())}
        onBack={stage > 0 ? () => setStage((stage - 1) as Stage) : undefined} onClose={finish} />,
      document.body,
    );
  }
  return null;
}

function Welcome({ picked, onNext, onSkip }: { picked: number; onNext: () => void; onSkip: () => void }) {
  return (
    <section aria-labelledby="welcome-title" className="card fade-in mb-4 border-blue/40 p-5"
      onKeyDown={(e) => e.key === "Escape" && onSkip()}
      style={{ background: "linear-gradient(120deg,#131c36,#10172a 70%)" }}>
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 id="welcome-title" className="text-base font-bold">Welcome to Trend Radar</h2>
          <p className="mt-1 text-sm text-muted">
            Pick up to {MAX_PICKS} things you work on. Matching trends get “Affects you” and fill the For you tab.
          </p>
        </div>
        <button onClick={onSkip} className="shrink-0 text-[13px] text-muted hover:text-ink2">Skip</button>
      </div>
      <div className="mt-4"><InterestChips max={MAX_PICKS} /></div>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <button onClick={onNext} className="h-9 rounded-lg bg-blue px-4 text-[13px] font-semibold text-white">
          {picked ? "Next: quick tour" : "Show me around"}
        </button>
        <span className="text-xs text-faint" aria-live="polite">{picked}/{MAX_PICKS} picked · saved in this browser only</span>
      </div>
    </section>
  );
}

/** First element for a tour target that is actually laid out (hero first, then the first row). */
function findTarget(name: string): HTMLElement | null {
  for (const el of document.querySelectorAll<HTMLElement>(`[data-tour="${name}"]`)) {
    const r = el.getBoundingClientRect();
    if (r.width > 0 && r.height > 0) return el;
  }
  return null;
}

const CALLOUT_W = 290;

function TourStep({ step, onNext, onBack, onClose }: { step: number; onNext: () => void; onBack?: () => void; onClose: () => void }) {
  const s = STEPS[step];
  const next = useRef<HTMLButtonElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState<{ top: number; left: number; arrow: number; above: boolean } | null>(null);
  const close = useRef(onClose);
  useEffect(() => { close.current = onClose; });

  // Return focus to wherever it was before the tour once it ends.
  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close.current();
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); prev?.focus?.({ preventScroll: true }); };
  }, []);

  useEffect(() => {
    const el = findTarget(s.target);
    if (!el) {
      const id = requestAnimationFrame(() => close.current()); // nothing to point at (empty radar)
      return () => cancelAnimationFrame(id);
    }
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    el.scrollIntoView({ block: "center", behavior: reduce ? "auto" : "smooth" });
    const old = { outline: el.style.outline, offset: el.style.outlineOffset, radius: el.style.borderRadius };
    el.style.outline = "2px solid #4f8cff";
    el.style.outlineOffset = "4px";
    el.style.borderRadius = "8px";
    let frame = 0;
    const place = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const r = el.getBoundingClientRect();
        const vw = document.documentElement.clientWidth;
        const w = Math.min(CALLOUT_W, vw - 24);
        const h = box.current?.offsetHeight ?? 150;
        const left = Math.max(12, Math.min(r.left + r.width / 2 - w / 2, vw - w - 12));
        const above = r.bottom + 12 + h > window.innerHeight && r.top - 12 - h > 0;
        setPos({ top: above ? r.top - 12 - h : r.bottom + 12, left, arrow: r.left + r.width / 2 - left, above });
      });
    };
    place();
    next.current?.focus({ preventScroll: true });
    window.addEventListener("scroll", place, true);
    window.addEventListener("resize", place);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("scroll", place, true);
      window.removeEventListener("resize", place);
      el.style.outline = old.outline;
      el.style.outlineOffset = old.offset;
      el.style.borderRadius = old.radius;
    };
  }, [s.target]);

  return (
    <div ref={box} role="dialog" aria-modal="false" aria-labelledby="tour-title" aria-describedby="tour-text"
      className="fixed z-40 rounded-xl border border-blue/50 bg-panel p-4 shadow-2xl"
      style={{ top: pos?.top ?? -9999, left: pos?.left ?? 0, width: `min(${CALLOUT_W}px, calc(100vw - 24px))`, opacity: pos ? 1 : 0 }}>
      {pos && (
        <span aria-hidden className={`absolute size-3 rotate-45 border-blue/50 bg-panel ${pos.above ? "-bottom-[7px] border-b border-r" : "-top-[7px] border-l border-t"}`}
          style={{ left: Math.max(14, Math.min(pos.arrow - 6, CALLOUT_W - 26)) }} />
      )}
      <div className="flex items-center justify-between">
        <h2 id="tour-title" className="text-sm font-bold">{s.title}</h2>
        <span className="font-mono text-[11px] text-faint">{step + 1} of {STEPS.length}</span>
      </div>
      <p id="tour-text" className="mt-1.5 text-[13px] leading-relaxed text-ink2">{s.text}</p>
      <div className="mt-3 flex items-center gap-2">
        <button onClick={onClose} className="mr-auto text-[12.5px] text-muted hover:text-ink2">Skip tour</button>
        {onBack && <button onClick={onBack} className="h-8 rounded-lg border border-line2 px-3 text-[12.5px] text-ink2 hover:border-blue/60">Back</button>}
        <button ref={next} onClick={onNext} className="h-8 rounded-lg bg-blue px-3 text-[12.5px] font-semibold text-white">
          {step < STEPS.length - 1 ? "Next" : "Done"}
        </button>
      </div>
    </div>
  );
}
