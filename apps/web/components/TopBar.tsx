"use client";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Logo } from "./ui";
import { STALE_MS, timeAgo } from "@/lib/format";
import { InterestsSheet } from "./InterestsSheet";
import { useNow } from "@/lib/local";
import type { Range } from "@/lib/types";

const NAV = [
  { href: "/signal", label: "Signal" },
  { href: "/", label: "Radar" },
  { href: "/brief", label: "Brief" },
  { href: "/scorecard", label: "Scorecard" },
  { href: "/concepts", label: "My concepts" },
];

/** Link to the RSS feed. A plain <a>: the feed is XML, not a page to prefetch or route to. */
function RssLink({ className = "" }: { className?: string }) {
  return (
    <a href="/feed.xml" aria-label="RSS feed" title="RSS feed"
      className={`inline-flex size-7 shrink-0 items-center justify-center rounded-md text-muted hover:text-orange ${className}`}>
      <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden fill="currentColor">
        <circle cx="3" cy="13" r="2" />
        <path d="M1 6.5v2.2A6.3 6.3 0 0 1 7.3 15h2.2A8.5 8.5 0 0 0 1 6.5Z" />
        <path d="M1 1.8V4a11 11 0 0 1 11 11h2.2A13.2 13.2 0 0 0 1 1.8Z" />
      </svg>
    </a>
  );
}

export function TopBar({ lastUpdated }: { lastUpdated: string | null }) {
  const path = usePathname();
  const router = useRouter();
  const params = useSearchParams();
  const now = useNow();
  const [open, setOpen] = useState(false);
  const urlQ = params.get("q") ?? "";
  const [q, setQ] = useState(urlQ);
  // Empty the box when the query is cleared elsewhere ("clear" link, navigating home).
  // Only on clear: syncing every URL change would fight the debounced typing below.
  const [seenQ, setSeenQ] = useState(urlQ);
  if (urlQ !== seenQ) {
    setSeenQ(urlQ);
    if (urlQ === "") setQ("");
  }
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

  // Live search: push the query to the URL 250 ms after typing stops (Enter still applies it at once).
  const typed = useRef(false);
  useEffect(() => {
    if (!typed.current) return;
    const t = setTimeout(() => update({ q: q.trim() || null }), 250);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q]);

  const stale = lastUpdated && now ? now - new Date(lastUpdated).getTime() > STALE_MS : false;

  return (
    <header className="sticky top-0 z-30 border-b border-line bg-bg/95 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-[1280px] items-center gap-4 px-4 md:px-8">
        <Link href="/" className="flex shrink-0 items-center gap-2.5 whitespace-nowrap text-lg font-bold"><Logo />Trend Radar</Link>
        <nav aria-label="Main" className="ml-2 hidden shrink-0 items-center gap-5 whitespace-nowrap text-[13.5px] font-semibold md:flex">
          {NAV.map((n) => (
            <Link key={n.href} href={n.href} aria-current={path === n.href ? "page" : undefined}
              className={path === n.href ? "text-white" : "text-muted hover:text-ink2"}>{n.label}</Link>
          ))}
          <RssLink className="-ml-2" />
        </nav>
        <div className="hidden shrink-0 items-center gap-1.5 whitespace-nowrap text-xs text-muted xl:flex" title={lastUpdated ?? ""}>
          <span className={`size-[7px] rounded-full ${stale ? "bg-amber" : "bg-green"}`} />
          <span className={stale ? "text-amber" : ""}>Updated {now ? timeAgo(lastUpdated, now) : "…"}</span>
        </div>
        <form className="ml-auto hidden md:block" onSubmit={(e) => { e.preventDefault(); update({ q: q.trim() || null }); }}>
          <input value={q} type="search" aria-label="Search trends" onChange={(e) => { typed.current = true; setQ(e.target.value); }} placeholder="⌕  Search trends, terms, authors…"
            className="h-[34px] w-44 rounded-lg lg:w-60 border border-[#1f2a47] bg-card2 px-3 text-[13px] text-ink placeholder:text-[#66718f] focus:border-blue" />
        </form>
        <div className="hidden shrink-0 rounded-lg border border-[#1f2a47] bg-card2 p-[3px] text-xs sm:flex" role="group" aria-label="Time range">
          {(["24h", "7d", "30d"] as Range[]).map((r) => (
            <button key={r} onClick={() => update({ range: r === "7d" ? null : r })}
              className={`rounded-md px-2.5 py-1 ${range === r && path === "/" ? "bg-line2 text-white" : "text-muted hover:text-ink2"}`}>{r}</button>
          ))}
        </div>
        <RssLink className="ml-auto md:hidden" />
        <button onClick={() => setOpen(true)}
          className="h-8 shrink-0 whitespace-nowrap rounded-lg border border-[#1f2a47] bg-card2 px-3 text-[12.5px] text-ink2 hover:border-line2">⚙ Interests</button>
      </div>
      <nav aria-label="Main" className="no-scrollbar flex items-center gap-3.5 overflow-x-auto whitespace-nowrap border-t border-line px-4 py-1.5 text-[13px] font-semibold md:hidden">
        {NAV.map((n) => (
          <Link key={n.href} href={n.href} aria-current={path === n.href ? "page" : undefined}
            className={path === n.href ? "text-white" : "text-muted"}>{n.label}</Link>
        ))}
        <span className={`ml-auto shrink-0 text-xs font-normal ${stale ? "text-amber" : "text-muted"}`}>● {now ? timeAgo(lastUpdated, now) : ""}</span>
      </nav>
      {/* Portal: the header's backdrop-blur would otherwise trap the fixed overlay inside it. */}
      {open && createPortal(<InterestsSheet onClose={() => setOpen(false)} />, document.body)}
    </header>
  );
}
