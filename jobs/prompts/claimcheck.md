# Check the claims in a viral post

A post on {site} is getting far more engagement than its author usually gets. Check its claims
against the numbered sources. Source 1 is the post itself. Use only the sources.

Post by {handle} ({audience}):
"{text}"

## Sources

{sources}

## Output

Reply with only one JSON object:

- `claim_summary`: the post's main claim in one neutral sentence. `claim_summary_source_ids`: the source numbers it comes from, e.g. `[1]` for the post itself. A Hacker News link post is only a title, so when the linked article (source 2) states the claim, cite it too, e.g. `[1, 2]`.
- `claim_rows`: `[{"claim": "what the post says", "finding": "what the evidence shows", "status": "ok"|"warn"|"false", "source_ids": [n]}]`. Findings must cite a source other than the post itself (2 or higher).
- `verdict`: `"checks_out"`, `"overstated"`, `"unverified"` (no evidence either way) or `"false"`. A claim that the evidence only supports as an estimate, a projection, a lab result or "under assumptions" (hypothetical hardware, best case, one benchmark) is `"overstated"`, not `"checks_out"`, when the post states it as fact.
- `context`: `{"text": "2 sentences of background for a newcomer", "source_ids": [n]}`.

If there is no primary source (paper, repo, demo, proof, data), the verdict is "unverified" and
`claim_rows` is empty.
