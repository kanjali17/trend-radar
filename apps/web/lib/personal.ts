import type { RankedTopic } from "./radar";

export const stack = ["React", "TypeScript", "Rust"];
const aliases: Record<string, string[]> = {
  "Coding agents": ["Codex", "Claude Code", "coding agent", "GitHub Copilot"],
  "Speech recognition": [
    "transcription",
    "speech to text",
    "transcribe",
    "Whisper",
  ],
  "Local models": [
    "Ollama",
    "llama.cpp",
    "LM Studio",
    "local inference",
    "MLX",
    "local models",
    "local AI",
  ],
  "Video generation": ["text to video", "video models"],
  "Music generation": ["text to music", "music generator"],
  "Image generation": ["text to image", "image generator"],
  Retrieval: ["embeddings", "vector search", "semantic search"],
  iOS: ["SwiftUI", "Xcode"],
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
  "Coding agents",
  "Speech recognition",
  "Local models",
  "Video generation",
  "Music generation",
  "Image generation",
  "Retrieval",
  "iOS",
  "Android",
  "Gemini",
  "Claude",
  "ChatGPT",
  "Qwen",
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

const normalize = (text: string) =>
  " " +
  text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim() +
  " ";

// Recall must match visible, cited content or a story title. A category tag alone is too broad.
export function recallMatch(t: RankedTopic, labels: string[]) {
  const fields = [t.name, t.lead?.text, t.audience?.text]
    .filter((x): x is string => !!x)
    .map(normalize);
  const allowed = labels.filter((label) => recallTopics.includes(label));
  for (const field of fields) {
    for (const label of allowed) {
      if (field.includes(normalize(label))) return { label, term: label };
    }
    for (const label of allowed) {
      const term = aliases[label]?.find((word) =>
        field.includes(normalize(word)),
      );
      if (term) return { label, term };
    }
  }
  return null;
}

function matches(t: RankedTopic, tag: string) {
  if (t.interest_tags.includes(tag)) return true;
  const fields = [t.name, t.lead?.text ?? "", ...t.glossaryTerms].map(
    normalize,
  );
  return [tag, ...(Object.hasOwn(aliases, tag) ? aliases[tag] : [])].some(
    (term) => fields.some((field) => field.includes(normalize(term))),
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
    .filter((t) => t.source_count >= 2)
    .map((t) => {
      const direct = picks.find((x) => matches(t, x));
      const inferred = recallMatch(t, recall);
      const similar = t.interest_tags.find((x) => related.has(x));
      const [weight, reason] = follows.includes(t.slug)
        ? ([5, "Following"] as const)
        : direct
          ? ([4, "Your picks · " + direct] as const)
          : saved.includes(t.slug)
            ? ([3, "Saved"] as const)
            : inferred
              ? ([
                  inferred.label === inferred.term ? 2.5 : 2,
                  "Recall · " + inferred.label,
                ] as const)
              : similar
                ? ([1, "Like your saves or follows · " + similar] as const)
                : ([0, ""] as const);
      const explanation =
        inferred &&
        reason.startsWith("Recall · ") &&
        inferred.term !== inferred.label
          ? reason + " → " + inferred.term
          : reason;
      return {
        t,
        reason,
        explanation,
        score: weight + (changes.includes(t.slug) ? 6 : 0),
      };
    })
    .filter((x) => x.reason)
    .sort((a, b) => b.score - a.score || a.t.rank - b.t.rank);
}
