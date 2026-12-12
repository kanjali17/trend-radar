"use client";
import { useEffect } from "react";
import { EMPTY, KEYS, useLocal } from "@/lib/local";
import { followBadge, type FollowChange, type SeenMap } from "@/lib/visits";
import type { Verdict } from "@/lib/types";

const NO_SEEN: SeenMap = {};

export function useSeen() {
  return useLocal<SeenMap>(KEYS.seen, NO_SEEN);
}

/**
 * Follow toggle. With `heat` and `legit` (the Trend page passes them), opening a followed topic
 * records what the user saw, which clears its "changed" badge on the Radar.
 */
export function FollowButton({ slug, heat, legit }: { slug: string; heat?: number; legit?: Verdict }) {
  const [follows, setFollows] = useLocal<string[]>(KEYS.follows, EMPTY);
  const [, setSeen] = useSeen();
  const on = follows.includes(slug);
  const known = heat != null && legit != null;

  useEffect(() => {
    if (!on || heat == null || legit == null) return;
    const h = Math.round(heat);
    setSeen((prev) => (prev[slug]?.heat === h && prev[slug]?.legit === legit ? prev : { ...prev, [slug]: { heat: h, legit, at: Date.now() } }));
  }, [on, slug, heat, legit, setSeen]);

  function toggle() {
    setFollows((p) => (p.includes(slug) ? p.filter((s) => s !== slug) : [...p, slug]));
    if (on) {
      setSeen((prev) => {
        const next = { ...prev };
        delete next[slug];
        return next;
      });
    } else if (known) {
      setSeen((prev) => ({ ...prev, [slug]: { heat: Math.round(heat), legit, at: Date.now() } }));
    }
  }

  return (
    <button
      onClick={toggle}
      aria-pressed={on}
      className={`h-8 rounded-lg border px-3 text-[12.5px] font-semibold ${on ? "border-blue bg-blue/15 text-blue" : "border-line2 text-ink2 hover:border-blue/60"}`}
    >
      {on ? "✓ Following" : "+ Follow"}
    </button>
  );
}

/** "More important now" / "Verdict changed" on a followed topic that changed since the user last opened it. */
export function FollowChangeBadge({ c }: { c: FollowChange }) {
  const text = followBadge(c);
  const verdict = c.verdict ? ` Verdict was ${c.verdict.from.replace("_", " ")}, now ${c.verdict.to.replace("_", " ")}.` : "";
  return (
    <span title={`Changed since you last opened it.${verdict}`}
      className="inline-flex items-center gap-1 whitespace-nowrap rounded-full border border-blue/40 bg-blue/12 px-2 py-0.5 text-[11px] font-semibold text-blue">
      <span aria-hidden>★</span><span className="sr-only">Followed topic changed: </span>{text}
    </span>
  );
}

export function AffectsBadge({ tags }: { tags: string[] }) {
  const [interests] = useLocal<string[]>(KEYS.interests, EMPTY);
  if (!tags.some((t) => interests.includes(t))) return null;
  return <span className="text-[11px] font-bold text-green">● Affects you</span>;
}
