"use client";
import { fmtDate, timeAgo } from "@/lib/format";
import { useNow } from "@/lib/local";

/** Relative time computed in the browser, so server-rendered (cached) pages never freeze "now". */
export function TimeAgo({ iso }: { iso: string | null | undefined }) {
  const now = useNow();
  if (!iso) return null;
  return <time dateTime={iso} title={new Date(iso).toLocaleString()}>{now ? timeAgo(iso, now) : fmtDate(iso)}</time>;
}
