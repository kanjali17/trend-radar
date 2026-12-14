# Importance: how Trend Radar decides what news matters

Research: [/mnt/project-files/trend-radar/importance-ranking.md] (Techmeme, Google News, HN, Artifact, newsroom news values). Code: `jobs/importance.py`, `jobs/actors.py`.

Heat says how much louder a topic is today than last week. It can't tell a loud joke app from a quiet launch that changes your work, and it doesn't know who is speaking. Importance asks whether a builder would be worse off not knowing this.

| Part | Weight | What it measures |
|---|---|---|
| Corroboration | 0.10 | Independent source families among the topic's items (HN, Reddit, GitHub, HF, papers, RSS blogs), not counting HN/Reddit reposts under 50 points and 20 comments: `min(families − 1, 4) / 4`. X and Bluesky posts are not topic members; they count through Discussion |
| Discussion | 0.35 | Credible voices kept by the voice filter (summed credibility), or HN/Reddit comment volume, saturating: ~3 strong voices or ~200 comments ≈ 0.63 |
| Actor | 0.15 | 1.0 for a tier-1 company's own announcement (newsroom, blog, docs, official X account; found in an item's URL or the link an HN/Reddit post points to), 0.75 for tier 2. A repo or model in its org only (no announcement): 0.8 or 0.6. A story *about* a tier-1 company or its leaders (e.g. Jensen Huang) gets 0.7, tier 2 gets 0.5, anyone else 0.3. User content on company hosts (chatgpt.com/share, community forums, Google Docs, app stores, GitHub issues) is never first-party |
| Event | 0.15 | launch 1.0, security 0.9, product change (shutdowns, price hikes) 0.85, policy 0.8, drama (including layoffs and big departures) 0.7, research 0.7, open source 0.7, funding 0.7 (1.0 at $1B+), other news 0.5, evergreen 0.2 (Ask/Show/Launch HN, how-tos, tutorials, essays, listicles; their total is also ×0.7). The rule matching earliest in the headline wins; security beats launch. A tier-1 company's own announcement whose summary has no event word ("Anthropic's new flagship model") is treated as a launch at weight 0.7 when it is named like a product (a version number or one of the company's product names, and not a question like "How much water does AI use?"), and is must-know only with big discussion and heat 60+; its own how-to, tips or year-in-review post is plain news. Evergreen applies only when no event rule matched or the story is a loose launch from nobody in particular, so a how-to thread can't hide a major launch |
| Attention | 0.15 | Today's heat / 100 |
| Substance | 0.10 | A primary source: the company's own post, a paper, a repo or a model |

`importance = 100 × base × freshness`. Freshness is never below attention: heat counts only the last 24h, so a hot topic is current whatever its items' dates say. Freshness halves at a rate set by event type: drama and other news 24h, launch, open source and product change 48h, research and funding 72h, policy and security 96h, with a floor of 0.25. Age counts from the start of the current burst (the earliest activity in the last 36h), so a long-lived topic that gets a real launch today is fresh again. Repos and models are re-fetched every run, so their fetch time never counts as activity.

**Must-know** (at least 80): a tier-1 company's own announcement of a launch or security event, posted in the last 72h (counted from the company's own post or an HN/Reddit/X thread linking it; when only articles link it, from the earliest one, so a follow-up post doesn't restart the clock), confirmed by an independent source that people engaged with, and noticed now (heat 45+, HN/Reddit discussion from the last 36h, or 3+ families active in the last 36h; Signal voices don't count as "now" because they cover 3 days). A tier-1 launch or security story seen only through coverage, a partner's page or the company's repo gets a floor of 75 (the company must lead the headline: "tiny lab beats GPT-5" is not OpenAI news) when coverage is broad and active. Rumours and teasers ("reportedly", "is said to", "teases", "coming next month", "will launch") are never must-know; a hedge in the "why it matters" clause ("which could reshape coding") is not a rumour.

**Other floors.** A tier-1 company's own launch, security, policy or research post stays at 40+ for 48h even if nobody has picked it up yet (Anthropic's risk report update had an 11-point HN repost and heat 0 the next day). A tier-1 company's own launch, security, policy, research or product-change post that drew a real thread elsewhere (100+ points or 50+ comments) stays at 50+ for 72h, after the 24h heat window has moved on. A security, launch or policy story that everyone is discussing (huge fresh discussion, heat 85+, and a known company or 3+ source families) gets 70+, so a Cloudflare or GitHub outage ranks near the top. A security story about a tier-1 company's product under active attack ("actively exploited", "in the wild", "mass exploitation", "zero-day") stays at 45+ for 48h, because people running it need to know before HN catches up (Dec 12: a mass-exploited Windows flaw had an 18-point HN thread and ranked 51st).

**Drama and small creators** (anjali, Dec 12): industry drama involving major companies or people is news and ranks well. Low-signal drama ranks low through the other parts: no major actor, few sources and thin discussion. Small creators whose posts break out pass the voice filter (`voices.breakout_reach`). They raise a topic's Discussion through the Signal's credible voices and show on the breakout rail. They don't add a source family, because X posts aren't topic members.

**Checking it:** `jobs/tests/test_importance.py` replays a realistic day. The order must be big-company launches, then major-figure drama and real research, then loud noise. `scripts/importance_backtest.py` (Actions: importance-backtest) ranks stored past days by heat and by importance side by side.

**Golden-set eval** (`jobs/eval_golden.py`, run in CI by `jobs/tests/test_importance_eval.py`): for each stored day, stories a builder would be worse off missing were picked by hand from that day's raw HN, Reddit and RSS items (`jobs/tests/fixtures/golden_days.json`), not from any ranking. The fixture `stored_days.json` is the visible topics of each day as the DB had them (`importance-backtest` workflow with `dump=yes`). Weights were tuned on it (discussion up, corroboration and attention down).

| Day | Golden stories | Visible (2+ sources) | Heat top 10 | Importance top 10 |
|---|---|---|---|---|
| Dec 8 | 3 | 1 | 0/1 | 1/1 |
| Dec 9 | 6 | 2 | 2/2 | 2/2 |
| Dec 10 | 10 | 4 | 3/4 | 4/4 |
| Dec 11 | 11 | 5 | 2/5 | 5/5 |
| Dec 12 | 8 | 4 | 2/4 | 3/4 |

Of visible golden stories, importance finds 15 of 16 (94%), heat 9 of 16 (56%). The bigger gap is coverage: 22 of 38 golden stories never became visible, because they appeared on one source only (big HN-only stories such as the TRACE Act threads, DeepSeek's IPO, GitHub Sponsors' fee) while arXiv plus HF listings of the same paper count as two sources and fill the list. Ranking can't fix that; more independent sources (editor feeds) and counting a paper's arXiv and HF listings as one source can. Limits: the golden set covers the same days the weights were tuned on, so each new stored day should be added as a held-out check; on Dec 8 heat had no live topics, so that day's comparison is trivially won; the fixture keeps the top 12 items per topic.

