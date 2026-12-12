/** "From the labs": official posts from big tech and AI companies (jobs/labs.py LAB_ACCOUNTS). */

/** Companies the job reads, in display order. Keep in step with jobs/labs.py. */
export const COMPANIES = [
  "Anthropic", "OpenAI", "Google", "Meta", "Microsoft", "Apple", "Nvidia", "Amazon",
  "xAI", "Mistral", "DeepSeek", "Alibaba", "Hugging Face", "GitHub",
] as const;

export interface LabPost {
  external_id: string;
  company: string;
  handle: string;
  url: string;
  text: string;
  links: string[] | null;
  likes: number | null;
  reposts: number | null;
  replies: number | null;
  posted_at: string | null;
}

export const LAB_COLS = "external_id,company,handle,url,text,links,likes,reposts,replies,posted_at";

/** Posts from the reader's companies, newest first; no picks means every company. */
export function forCompanies(posts: LabPost[], picked: string[]): LabPost[] {
  const set = new Set(picked);
  return posts
    .filter((p) => !set.size || set.has(p.company))
    .sort((a, b) => Date.parse(b.posted_at ?? "") - Date.parse(a.posted_at ?? "") || 0);
}

/** Companies that posted, with counts, in COMPANIES order (unknown names last). */
export function companyCounts(posts: LabPost[]): { company: string; n: number }[] {
  const n = new Map<string, number>();
  for (const p of posts) n.set(p.company, (n.get(p.company) ?? 0) + 1);
  const order = (c: string) => { const i = (COMPANIES as readonly string[]).indexOf(c); return i < 0 ? 99 : i; };
  return [...n].map(([company, k]) => ({ company, n: k })).sort((a, b) => order(a.company) - order(b.company));
}

/** Post text for display: t.co links dropped (the post link sits beside it), whitespace tidied. */
export function labText(text: string): string {
  return text.replace(/https:\/\/t\.co\/\w+/g, "").replace(/[ \t]+\n/g, "\n").replace(/\n{3,}/g, "\n\n").trim();
}
