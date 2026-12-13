export type Category = "Models" | "Tools" | "Research" | "Companies" | "Drama";
export const CATEGORIES: Category[] = ["Models", "Tools", "Research", "Companies", "Drama"];
export type Verdict = "verified" | "mixed" | "mostly_hype" | "too_early";
export type ClaimVerdict = "checks_out" | "overstated" | "unverified" | "false";
export type Action = "try" | "read" | "skip";

export const INTERESTS = [
  "python", "llm-apps", "computer-vision", "robotics", "mobile", "infra", "startups", "research", "policy",
] as const;
export type Interest = (typeof INTERESTS)[number];

export interface Cited { text: string; source_ids: number[] }
export interface LegitRow { claim: string; finding: string; status: "ok" | "warn" | "false"; source_ids: number[] }
export interface Take { side: "bull" | "bear"; text: string; author: string; role?: string | null; source_id: number }
export interface TimelineEvent { date: string; event: string; source_id: number }
/** source_ids is missing on explainers generated before glossary terms were cited: treat as uncited. */
export interface GlossaryTerm { term: string; definition: string; source_ids?: number[] | null }

export interface Explainer {
  topic_id: number;
  summary: Cited[] | null;
  eli5: Cited[] | null;
  affects: string | null;
  /** Backs `affects`. Null or missing on rows written before migration 0008: uncited. */
  affects_source_ids?: number[] | null;
  action: Action | null;
  action_label: string | null;
  action_url: string | null;
  action_meta: string | null;
  action_reason: string | null;
  /** Backs `action_reason` (the Skip reason). Null or missing on old rows: uncited. */
  action_source_ids?: number[] | null;
  legit_verdict: Verdict | null;
  legit_confidence: "low" | "medium" | "high" | null;
  legit_rows: LegitRow[] | null;
  takes: Take[] | null;
  timeline: TimelineEvent[] | null;
  glossary: GlossaryTerm[] | null;
  related_topic_ids: number[] | null;
  generated_at: string;
}

export interface Source {
  id: number;
  topic_id: number | null;
  breakout_id: number | null;
  kind: "origin" | "primary" | "discussion" | "post" | "x_post";
  title: string | null;
  site: string | null;
  author: string | null;
  url: string;
  published_at: string | null;
  engagement: string | null;
  captured_at: string;
  available: boolean;
}

export interface TopicRow {
  id: number;
  slug: string;
  name: string;
  one_liner: string | null;
  category: Category | null;
  first_seen: string;
  heat_score: number;
  velocity: number;
  status: "rising" | "peaking" | "fading" | null;
  source_count: number;
  /** A tier-1 AI lab's own launch, security or policy post: shown before a second source picks it up. */
  official?: boolean;
  interest_tags: string[];
  updated_at: string;
  /** Importance 0-100 (jobs/rank.py, docs/importance.md); 0 before the ranking job has scored it. */
  importance: number;
  must_know: boolean;
  /** The score's parts plus `why`: plain-words reasons it is on the list. */
  importance_parts: { why?: unknown; event_type?: string } | null;
}

export interface TopicCard extends TopicRow {
  lesson: { term: GlossaryTerm; sources: Pick<Source, "id" | "url">[] } | null;
  lead: Cited | null;
  audience: Cited | null;
  references: Pick<Source, "url" | "kind" | "id">[];
  legit: Verdict;
  action: Action | null;
  topTake: Take | null;
  glossaryTerms: string[];
}

export interface BreakoutCard {
  id: number;
  breakout_ratio: number;
  verdict: ClaimVerdict | null;
  claim_summary: string | null;
  /** Backs `claim_summary`. Null or missing on rows written before migration 0008: uncited. */
  claim_summary_source_ids?: number[] | null;
  context: string | null;
  claim_rows: LegitRow[] | null;
  hourly_engagement: number[] | null;
  topic_id: number | null;
  detected_at: string;
  item: {
    source: string | null;
    score: number | null;
    comments: number | null;
    url: string;
    title: string | null;
    body: string | null;
    author: string | null;
    author_followers: number | null;
    likes: number | null;
    reposts: number | null;
    views: number | null;
    posted_at: string | null;
  };
}
