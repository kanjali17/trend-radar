"use client";
import { EMPTY, KEYS, useLocal } from "@/lib/local";

export function FollowButton({ slug }: { slug: string }) {
  const [follows, setFollows] = useLocal<string[]>(KEYS.follows, EMPTY);
  const on = follows.includes(slug);
  return (
    <button
      onClick={() => setFollows((p) => (p.includes(slug) ? p.filter((s) => s !== slug) : [...p, slug]))}
      className={`h-8 rounded-lg border px-3 text-[12.5px] font-semibold ${on ? "border-blue bg-blue/15 text-blue" : "border-line2 text-ink2 hover:border-blue/60"}`}
    >
      {on ? "✓ Following" : "+ Follow"}
    </button>
  );
}

export function AffectsBadge({ tags }: { tags: string[] }) {
  const [interests] = useLocal<string[]>(KEYS.interests, EMPTY);
  if (!tags.some((t) => interests.includes(t))) return null;
  return <span className="text-[11px] font-bold text-green">● Affects you</span>;
}
