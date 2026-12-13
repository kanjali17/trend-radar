/** An Ask HN question with no link asks rather than claims, so a claim check has nothing to judge. */
export function isQuestion(it: { source?: string | null; title: string | null; body: string | null }): boolean {
  return it.source === "hn" && /^ask hn\b/i.test((it.title ?? "").trim()) && !/https?:\/\//.test(it.body ?? "");
}

/** The badge a breakout shows: "question" for an unchecked Ask HN question, else its claim verdict. */
export function breakoutBadge<V extends string>(verdict: V, it: Parameters<typeof isQuestion>[0]): V | "question" {
  return verdict === "unverified" && isQuestion(it) ? "question" : verdict;
}
