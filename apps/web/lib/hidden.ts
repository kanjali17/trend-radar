// "Not interested": stories the reader dismissed, and the rule that pushes similar stories down.
// Type-only imports: the unit tests load this module directly with Node's type stripping.
import type { RankedTopic } from "./radar";

/** localStorage key (synced to the account, lib/merge.ts). */
export const HIDDEN_KEY = "tr.hidden";

/** { [slug]: what was dismissed, kept after the story leaves the radar so similar ones stay down }. */
export type HiddenMap = Record<string, { at: number; words: string[] }>;

/** Most dismissals kept; the oldest go first. Keeps the account row far under its size cap. */
export const MAX_HIDDEN = 300;

// Words that say nothing about what a story is about: dismissing one OpenAI story must not push
// down every OpenAI story, and dismissing a "new model" must not push down every model.
const GENERIC = new Set(
  (
    "the a an and or of for to in on with by from at as is are be its it this that new now open opens " +
    "release released releases launch launches launched launching ships ship shipped update updated " +
    "updates announces announced introduces introducing version model models llm llms ai agi " +
    "tool tools paper papers research lab labs company companies startup startups api apis app apps " +
    "first more less than over into about after how why what you your use uses using via vs " +
    "openai anthropic google deepmind meta microsoft nvidia apple amazon xai mistral deepseek qwen alibaba " +
    "gpt chatgpt claude gemini llama grok github hugging face huggingface small large big faster better " +
    "free source weights local based support adds day week year " +
    "inference training code runs step coding agent agents benchmark benchmarks developer developers " +
    "fast fastest cheap cheaper consumer people users team teams " +
    // Size and variant names shared across unrelated model families.
    "flash mini nano lite turbo ultra plus preview beta instruct base chat medium edition thinking reasoning"
  ).split(" "),
);

/** The distinctive words of a story's name and one-liner, for "similar to what you dismissed". */
export function wordsOf(t: Pick<RankedTopic, "name" | "one_liner">): string[] {
  const text = `${t.name} ${t.one_liner ?? ""}`.toLowerCase();
  const words = text.match(/[a-z][a-z0-9]+/g) ?? [];
  return [...new Set(words.filter((w) => w.length >= 4 && !GENERIC.has(w)).map(stem))];
}

/** Fold plurals so "music models" and "music model" share words. */
function stem(w: string): string {
  return w.length > 4 && w.endsWith("s") && !w.endsWith("ss") ? w.slice(0, -1) : w;
}

/** Add a dismissal. Returns a new map capped at MAX_HIDDEN, newest kept. */
export function hide(map: HiddenMap, t: Pick<RankedTopic, "slug" | "name">, now: number): HiddenMap {
  // Only the name: a one-liner's extra words ("runs on consumer GPUs") would match unrelated stories.
  const next = { ...map, [t.slug]: { at: now, words: wordsOf({ name: t.name, one_liner: null }) } };
  const slugs = Object.keys(next);
  if (slugs.length <= MAX_HIDDEN) return next;
  const keep = slugs.sort((a, b) => next[b].at - next[a].at).slice(0, MAX_HIDDEN);
  return Object.fromEntries(keep.map((s) => [s, next[s]]));
}

export function unhide(map: HiddenMap, slug: string): HiddenMap {
  const next = { ...map };
  delete next[slug];
  return next;
}

/** A stored value of the right shape, or an empty map (a corrupt copy hides nothing). */
export function parseHidden(v: unknown): HiddenMap {
  if (!v || typeof v !== "object" || Array.isArray(v)) return {};
  const out: HiddenMap = {};
  for (const [slug, e] of Object.entries(v as Record<string, unknown>)) {
    if (!e || typeof e !== "object") continue;
    const { at, words } = e as { at?: unknown; words?: unknown };
    out[slug] = {
      at: typeof at === "number" ? at : 0,
      words: Array.isArray(words) ? words.filter((w): w is string => typeof w === "string") : [],
    };
  }
  return out;
}

/**
 * Whether a story looks like one the reader dismissed: its name shares a distinctive word with the
 * dismissed name (so "Stable Audio music model" is like a dismissed "ACE-Step music model"), or its
 * name and one-liner share two.
 */
export function similarTo(t: Pick<RankedTopic, "name" | "one_liner">, map: HiddenMap): boolean {
  const mine = new Set(wordsOf(t));
  const nameWords = new Set(wordsOf({ name: t.name, one_liner: null }));
  for (const e of Object.values(map)) {
    let shared = 0;
    for (const w of e.words) {
      // GENERIC is checked again so words added to it later stop matching old dismissals too.
      if (!mine.has(w) || GENERIC.has(w)) continue;
      shared++;
      if (shared >= 2 || nameWords.has(w)) return true;
    }
  }
  return false;
}

/**
 * The radar without dismissed stories, with stories like them moved below the rest (order otherwise
 * kept), so the next story fills the gap. Must-knows are never pushed down. `rank` is left as the
 * shared ranking's, so "Since your last visit" doesn't read a hidden story as everyone moving up;
 * the page numbers rows by their position in this list instead.
 */
export function applyHidden<T extends Pick<RankedTopic, "slug" | "name" | "one_liner" | "must_know">>(
  ranked: T[],
  map: HiddenMap,
): T[] {
  if (!Object.keys(map).length) return ranked;
  const shown = ranked.filter((t) => !Object.hasOwn(map, t.slug));
  const down = (t: T) => !t.must_know && similarTo(t, map);
  return [...shown.filter((t) => !down(t)), ...shown.filter(down)];
}
