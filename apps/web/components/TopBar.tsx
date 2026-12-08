"use client";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { Logo } from "./ui";
import { STALE_MS, timeAgo } from "@/lib/format";
import { InterestsSheet } from "./InterestsSheet";
import { useNow } from "@/lib/local";
import type { Range } from "@/lib/types";

const NAV = [
  { href: "/", label: "Radar" },
  { href: "/scorecard", label: "Scorecard" },
  { href: "/concepts", label: "My concepts" },
];

export function TopBar({ lastUpdated }: { lastUpdated: string | null }) {
  const path = usePathname();
  const router = useRouter();
  const params = useSearchParams();
  const now = useNow();
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState(params.get("q") ?? "");
  const range = (params.get("range") as Range) ?? "7d";

  function update(next: Record<string, string | null>) {
    const sp = new URLSearchParams(path === "/" ? params.toString() : "");
    for (const [k, v] of Object.entries(next)) {
      if (v) sp.set(k, v);
      else sp.delete(k);
    }
    const qs = sp.toString();
    router.push(qs ? `/?${qs}` : "/", { scroll: false });
  }

  const stale = lastUpdated && now ? now - new Date(lastUpdated).getTime() > STALE_MS : false;

  return (
    <header className="sticky top-0 z-30 border-b border-line bg-bg/95 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-[1280px] items-center gap-4 px-4 md:px-8">
        <Link href="/" className="flex items-center gap-2.5 text-lg font-bold"><Logo />Trend Radar</Link>
        <nav className="ml-4 hidden gap-5 text-[13.5px] font-semibold md:flex">
          {NAV.map((n) => (
            <Link key={n.href} href={n.href} className={path === n.href ? "text-white" : "text-muted hover:text-ink2"}>{n.label}</Link>
          ))}
        </nav>
        <div className="hidden items-center gap-1.5 text-xs text-muted lg:flex" title={lastUpdated ?? ""}>
          <span className={`size-[7px] rounded-full ${stale ? "bg-amber" : "bg-green"}`} />
          <span className={stale ? "text-amber" : ""}>Updated {now ? timeAgo(lastUpdated, now) : "…"}</span>
        </div>
        <form className="ml-auto hidden md:block" onSubmit={(e) => { e.preventDefault(); update({ q: q.trim() || null }); }}>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="⌕  Search trends, terms, authors…"
            className="h-[34px] w-60 rounded-lg border border-[#1f2a47] bg-card2 px-3 text-[13px] text-ink placeholder:text-[#66718f] focus:border-blue focus:outline-none" />
        </form>
        <div className="hidden rounded-lg border border-[#1f2a47] bg-card2 p-[3px] text-xs sm:flex" role="group" aria-label="Time range">
          {(["24h", "7d", "30d"] as Range[]).map((r) => (
            <button key={r} onClick={() => update({ range: r === "7d" ? null : r })}
              className={`rounded-md px-2.5 py-1 ${range === r && path === "/" ? "bg-line2 text-white" : "text-muted hover:text-ink2"}`}>{r}</button>
          ))}
        </div>
        <button onClick={() => setOpen(true)}
          className="ml-auto h-8 rounded-lg border border-[#1f2a47] bg-card2 px-3 text-[12.5px] text-ink2 hover:border-line2 md:ml-0">⚙ Interests</button>
      </div>
      <nav className="flex gap-5 border-t border-line px-4 py-2 text-[13px] font-semibold md:hidden">
        {NAV.map((n) => (
          <Link key={n.href} href={n.href} className={path === n.href ? "text-white" : "text-muted"}>{n.label}</Link>
        ))}
        <span className={`ml-auto text-xs font-normal ${stale ? "text-amber" : "text-muted"}`}>● {now ? timeAgo(lastUpdated, now) : ""}</span>
      </nav>
      {open && <InterestsSheet onClose={() => setOpen(false)} />}
    </header>
  );
}
