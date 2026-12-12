# Review: voice filter (PR 15), Dec 12, 2026

A separate reviewer agent probed `jobs/voices.py` with realistic tech posts and proved 8 problems with runs. All fixed in the same PR, each with a regression test in `jobs/tests/test_voices.py`.

1. Link-only posts about different papers collapsed as duplicates. Fingerprints now need 6 words and include the primary links.
2. "use code execution", "DM me if you shipped CUDA kernels" and "pump through jobs" counted as spam. Spam rules now need promo context.
3. Curly quotes and "I'll" let bait through. Text is normalized and the patterns cover contractions.
4. Hype was counted once per pattern, and "GPT-5" counted as detail. Every hype word counts now, and only a measurement (71%, 40ms, 8B) counts as detail.
5. Lookalike domains (evilgithub.com, docs.google.com, research.memecoin.xyz) counted as primary sources. Domains match whole labels, and docs sites come from an allowlist.
6. Topic term "AI" matched "rain". Terms match whole words.
7. A naive `created_at` crashed the batch. Naive dates are treated as UTC.
8. "If you follow me on this derivation" and "Bookmark this paper:" counted as bait. Those rules are anchored.

Open: HN users under 500 karma with no source link never pass. That is intended for now; revisit after a week of receipts.
