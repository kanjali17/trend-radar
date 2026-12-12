import { fmtNum } from "@/lib/format";
import type { SignalPost } from "@/lib/signal";

const SIDE = {
  pos: { title: "The case for", icon: "↑", cls: "border-green/30", head: "text-green" },
  neg: { title: "The case against", icon: "↓", cls: "border-red/30", head: "text-red" },
};

const SOURCE = { x: "X", hn: "Hacker News", bsky: "Bluesky" };

/** Show the post around the quote that backs its stance, with the quote highlighted. */
function excerpt(text: string, quote: string | null, max = 240): { before: string; hit: string; after: string } {
  const clean = text.replace(/\s+/g, " ").trim();
  const at = quote ? clean.toLowerCase().indexOf(quote.toLowerCase().replace(/\s+/g, " ").trim()) : -1;
  if (at < 0 || !quote) return { before: clean.length > max ? clean.slice(0, max - 1) + "…" : clean, hit: "", after: "" };
  const q = quote.replace(/\s+/g, " ").trim();
  const room = Math.max(0, max - q.length);
  const start = Math.max(0, at - Math.floor(room / 2));
  const end = Math.min(clean.length, at + q.length + Math.ceil(room / 2));
  return {
    before: (start > 0 ? "…" : "") + clean.slice(start, at),
    hit: clean.slice(at, at + q.length),
    after: clean.slice(at + q.length, end) + (end < clean.length ? "…" : ""),
  };
}

export function VoiceQuote({ post, side }: { post: SignalPost | null; side: "pos" | "neg" }) {
  const s = SIDE[side];
  if (!post) {
    return (
      <div className={`rounded-[10px] border border-dashed border-line2 p-3.5 text-[13px] text-faint`}>
        <div className={`text-[11px] font-bold uppercase tracking-wider ${s.head} opacity-60`}>{s.icon} {s.title}</div>
        <p className="mt-2">No credible {side === "pos" ? "positive" : "skeptical"} take yet.</p>
      </div>
    );
  }
  const e = excerpt(post.text, post.stance_quote);
  const who = post.source === "x" ? `@${post.author_handle}` : post.author_handle;
  return (
    <figure className={`flex flex-col rounded-[10px] border bg-card2 p-3.5 ${s.cls}`}>
      <div className={`text-[11px] font-bold uppercase tracking-wider ${s.head}`}>{s.icon} {s.title}{post.stance === "mixed" ? " (mixed)" : ""}</div>
      <blockquote className="mt-2 flex-1 text-[14px] leading-6 text-ink2">
        {e.before}{e.hit && <mark className="rounded bg-blue/20 px-0.5 text-ink">{e.hit}</mark>}{e.after}
      </blockquote>
      <figcaption className="mt-3 flex flex-wrap items-center gap-x-2 gap-y-1 text-[12px]">
        <span className="font-semibold text-ink">{post.author_name || who}</span>
        {post.author_name && <span className="text-muted">{who}</span>}
        {post.role && (
          <span className="rounded-full border border-blue/35 bg-blue/12 px-1.5 py-px text-[10.5px] font-semibold text-[#8fb2ff]">{post.role}</span>
        )}
        <a href={post.url} target="_blank" rel="noopener noreferrer" className="ml-auto whitespace-nowrap text-[#8fb2ff] hover:text-white">
          Open on {SOURCE[post.source] ?? post.source} ↗
        </a>
      </figcaption>
      {(post.reasons?.length > 0 || post.likes) && (
        <p className="mt-1.5 text-[11px] text-faint" title="Why the filter kept this post">
          Kept: {[...(post.reasons ?? []), post.likes ? `${fmtNum(post.likes)} likes` : null].filter(Boolean).join(" · ")}
        </p>
      )}
    </figure>
  );
}
