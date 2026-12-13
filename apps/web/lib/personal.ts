import type { RankedTopic } from "./radar";

export const stack = ["React", "TypeScript", "Rust"];
const aliases: Record<string, string[]> = {
  OpenAI: ["GPT", "ChatGPT", "Codex"],
  Anthropic: ["Claude"],
  Google: ["Gemini", "DeepMind"],
  Nvidia: ["CUDA"],
  React: ["Next.js", "ReactJS"],
  "llm-apps": ["LLM", "Claude", "Codex", "ChatGPT", "Gemini", "GPT"],
  "computer-vision": ["computer vision", "OpenCV"],
  infra: ["Kubernetes", "Docker", "Postgres", "GPU"],
  mobile: ["Android", "SwiftUI", "iOS"],
  research: ["arxiv", "NeurIPS"],
  robotics: ["robot"],
};
export const recallTopics = [
  "python",
  "llm-apps",
  "computer-vision",
  "robotics",
  "mobile",
  "infra",
  "startups",
  "research",
  "policy",
  ...stack,
  "OpenAI",
  "Anthropic",
  "Google",
  "Nvidia",
  "GitHub",
];

export function parseProfile(raw: string): string[] {
  const data = JSON.parse(raw);
  if (
    data?.version !== 1 ||
    Object.keys(data).length !== 2 ||
    !Array.isArray(data.topics) ||
    data.topics.length > recallTopics.length ||
    !data.topics.every(
      (x: unknown) => typeof x === "string" && recallTopics.includes(x),
    )
  )
    throw new Error("Invalid profile");
  return [...new Set<string>(data.topics)];
}

function matches(t: RankedTopic, tag: string) {
  if (t.interest_tags.includes(tag)) return true;
  const words = [t.name, t.lead?.text, ...t.glossaryTerms]
    .join(" ")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ");
  return [tag, ...(Object.hasOwn(aliases, tag) ? aliases[tag] : [])].some(
    (term) =>
      (" " + words + " ").includes(
        " " + term.toLowerCase().replace(/[^a-z0-9]+/g, " ") + " ",
      ),
  );
}

export function personalize(
  topics: RankedTopic[],
  picks: string[],
  recall: string[],
  follows: string[],
  saved: string[],
  changes: string[],
) {
  const related = new Set(
    topics
      .filter((t) => saved.includes(t.slug) || follows.includes(t.slug))
      .flatMap((t) => t.interest_tags),
  );
  return topics
    .filter((t) => t.source_count >= 2 || t.official)
    .map((t) => {
      const direct = picks.find((x) => matches(t, x));
      const inferred = recall.find((x) => matches(t, x));
      const similar = t.interest_tags.find((x) => related.has(x));
      const [weight, reason] = follows.includes(t.slug)
        ? ([5, "Following"] as const)
        : direct
          ? ([4, "Your picks · " + direct] as const)
          : saved.includes(t.slug)
            ? ([3, "Saved"] as const)
            : inferred
              ? ([2, "Recall · " + inferred] as const)
              : similar
                ? ([1, "Like your saves or follows · " + similar] as const)
                : ([0, ""] as const);
      return { t, reason, score: weight + (changes.includes(t.slug) ? 6 : 0) };
    })
    .filter((x) => x.reason)
    .sort((a, b) => b.score - a.score || a.t.rank - b.t.rank);
}
