import { fmtNum } from "@/lib/format";
import { excerpt, type SignalPost } from "@/lib/signal";

const SIDE = {
  pos: { title: "The case for", icon: "↑", cls: "border-green/30", head: "text-green" },
  neg: { title: "The case against", icon: "↓", cls: "border-red/30", head: "text-red" },
};

const SOURCE = { x: "X", hn: "Hacker News", bsky: "Bluesky" };

const TONE_BORDER = { positive: "border-green/30", skeptical: "border-red/30", mixed: "border-amber/30", neutral: "border-line2" };

export function VoiceQuote({ post, side, label }: { post: SignalPost | null; side: "pos" | "neg"; label?: string }) {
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
    <figure className={`flex flex-col rounded-[10px] border bg-card2 p-3.5 ${label ? TONE_BORDER[post.stance ?? "neutral"] : s.cls}`}>
      {!label && (
        <div className={`text-[11px] font-bold uppercase tracking-wider ${s.head}`}>{s.icon} {s.title}{post.stance === "mixed" ? " (mixed)" : ""}</div>
      )}
      <blockquote className={`${label ? "" : "mt-2 "}flex-1 text-[14px] leading-6 text-ink2`}>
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
      {((post.reasons?.length ?? 0) > 0 || (post.likes ?? 0) > 0) && (
        <p className="mt-1.5 text-[11px] text-faint" title="Why the filter kept this post">
          Kept: {[...(post.reasons ?? []), post.likes ? `${fmtNum(post.likes)} likes` : null].filter(Boolean).join(" · ")}
        </p>
      )}
    </figure>
  );
}
