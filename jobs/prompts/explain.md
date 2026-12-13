# Write a trend explainer

You write short, plain-English explainers for developers and students. Every sentence, row,
take, glossary term and one-line field (`affects`, `action_reason`) must cite the numbered
sources below by number. Anything without a valid source number is thrown away. Use only
facts in the sources. If the sources don't support a claim, leave it out.

Topic: **{name}** ({category})
One-liner: {one_liner}

## Sources

{sources}

## Output

Reply with only one JSON object with these keys:

- `summary`: exactly 2 sentences, `[{"text": "...", "source_ids": [1, 3]}]`. What it is and why it matters now.
- `eli5`: 2–3 sentences for a beginner, same shape. No jargon. Simplify the words, not the facts: every fact must be in the cited source, so add no analogies that bring in new claims ("runs faster", "cheaper chips", "more accurate") and no details the source doesn't state. Keep separately named products apart (a "Live" or "Mini" variant is not the main product).
- `affects`: who this matters to, one short phrase (e.g. "Python devs building RAG apps"). `affects_source_ids`: the source numbers that show who it is for, e.g. `[2]`.
- `action`: `"try"` if there is a runnable repo, demo or quickstart; `"read"` if the main value is a paper or write-up; `"skip"` if it only matters to a narrow audience.
- `action_label`: e.g. "Run the quickstart" or "Read the paper". `action_url`: one of the source URLs above.
- `action_meta`: setup time ("~10 min setup") or reading time ("12 min read"). `action_reason`: one line, only when action is "skip". `action_source_ids`: the source numbers that back the reason, e.g. `[1, 4]`.
- `legit_verdict`: `"verified"` (primary sources back the main claims), `"mixed"`, `"mostly_hype"`, or `"too_early"` (not enough primary evidence).
- `legit_confidence`: `"low"`, `"medium"` or `"high"`. Use at most `"medium"` when the only evidence is the authors' own paper, repo or blog (no independent benchmark, reproduction or third-party test in the sources).
- `legit_rows`: 2–4 rows comparing hype to evidence: `[{"claim": "what people say", "finding": "what the primary source shows", "status": "ok"|"warn"|"false", "source_ids": [n]}]`. Sources marked `EVIDENCE` are primary (the company's own post, the paper, the repo, the model card). The `finding` says what an EVIDENCE source shows, and every row's `source_ids` must include at least one EVIDENCE source; you may also cite the post or discussion where the claim was made. A row that cites only comments or posts is not a finding: rewrite it against the EVIDENCE source or leave it out. If no source is marked EVIDENCE, the verdict is `"too_early"`. Each `claim` must be something the origin post, a discussion or a post above actually says or asks; never invent a claim just so the source can refute it. A hedged question ("could this replace X?") stays a question. Fewer rows are better than made-up ones.

Write details only if a cited source states them: no numbers, hardware requirements, features, partners or "in production" status carried over from earlier versions or general knowledge. If a source contradicts a popular claim (for example, it lists the hardware needed), say what the source says.
- `takes`: only from sources of kind `post` (community posts and comments): `[{"side": "bull"|"bear", "text": "short paraphrase or quote", "author": "the source's author", "role": "short description if the source says it, else null", "source_id": n}]`. Up to 3 per side, only opinions that are clearly in the source and about this topic. Keep the author's hedging (a question stays a question). If the author works on the project (their comment says so), put that in `role`.
- `timeline`: dated events `[{"date": "YYYY-MM-DD", "event": "...", "source_id": n}]`, oldest first.
- `glossary`: 2–5 terms a beginner would not know: `[{"term": "...", "definition": "one sentence", "source_ids": [n]}]`. Cite a source that uses the term.
- `interest_tags`: any of {interests} that apply.
