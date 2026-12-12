"use client";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { STALE_MS, timeAgo } from "@/lib/format";
import { InterestsSheet } from "./InterestsSheet";
import { AccountButton } from "./Account";
import { useNow } from "@/lib/local";

const NAV = [
  { href: "/", label: "Radar" },
  { href: "/signal", label: "Signal" },
  { href: "/concepts", label: "My concepts" },
];

/** Link to the RSS feed. A plain <a>: the feed is XML, not a page to prefetch or route to. */
function RssLink({ className = "" }: { className?: string }) {
  return (
    <a
      href="/feed.xml"
      aria-label="RSS feed"
      title="RSS feed"
      className={`inline-flex size-7 shrink-0 items-center justify-center rounded-md text-muted hover:text-orange ${className}`}
    >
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

  function update(next: Record<string, string | null>) {
    const sp = new URLSearchParams(path === "/" ? params.toString() : "");
    for (const [k, v] of Object.entries(next)) {
      if (v) sp.set(k, v);
      else sp.delete(k);
    }
    const qs = sp.toString();
    router.replace(qs ? `/?${qs}` : "/", { scroll: false });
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
    <header className="mast edition">
      <div className="nameplate">
        <div className="dateline">
          {lastUpdated &&
            new Date(lastUpdated).toLocaleDateString("en-US", {
              weekday: "long",
              month: "long",
              day: "numeric",
              year: "numeric",
              timeZone: "UTC",
            })}
        </div>
        <Link href="/">Since</Link>
        <div className="dateline">
          AI &amp; technology
          <br />
          Morning edition
        </div>
      </div>
      <div className="tools">
        <nav aria-label="Main">
          {NAV.map((n) => (
            <Link key={n.href} href={n.href} aria-current={path === n.href ? "page" : undefined}>
              {n.label}
            </Link>
          ))}
        </nav>
        {lastUpdated && (
          <span className={stale ? "text-amber" : "text-muted"}>
            ● Updated {now ? timeAgo(lastUpdated, now) : "…"}
          </span>
        )}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            update({ q: q.trim() || null });
          }}
        >
          <input
            value={q}
            type="search"
            aria-label="Search trends"
            placeholder="Search trends…"
            onChange={(e) => {
              typed.current = true;
              setQ(e.target.value);
            }}
          />
        </form>
        <button onClick={() => setOpen(true)}>Interests</button>
        <RssLink />
        <AccountButton />
      </div>
      {open && createPortal(<InterestsSheet onClose={() => setOpen(false)} />, document.body)}
    </header>
  );
}
