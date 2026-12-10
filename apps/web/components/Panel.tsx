"use client";
import { useRouter } from "next/navigation";
import { useEffect, useRef } from "react";

export function Panel({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null;
    box.current?.focus();          // move focus into the panel; restore it on close
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && router.back();
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
      prev?.focus?.();
    };
  }, [router]);
  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <div className="absolute inset-0 bg-[#050810]/70" onClick={() => router.back()} />
      <div ref={box} tabIndex={-1} role="dialog" aria-modal="true" aria-label="Details"
        className="slide-in relative h-full w-full max-w-[780px] overflow-y-auto outline-none border-l border-[#26335a] bg-panel shadow-[-30px_0_60px_rgba(0,0,0,.5)]">
        <button onClick={() => router.back()} className="sticky top-3 z-10 float-right mr-4 mt-3 size-8 rounded-full border border-line2 bg-panel text-muted hover:text-ink" aria-label="Close">✕</button>
        <div className="px-6 py-8 md:px-9">{children}</div>
      </div>
    </div>
  );
}
