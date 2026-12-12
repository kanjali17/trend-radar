# Importance: how Trend Radar decides what news matters

Research: [/mnt/project-files/trend-radar/importance-ranking.md] (Techmeme, Google News, HN, Artifact, newsroom news values). Code: `jobs/importance.py`, `jobs/actors.py`.

Heat says how much louder a topic is today than last week. It can't tell a loud joke app from a quiet launch that changes your work, and it doesn't know who is speaking. Importance asks whether a builder would be worse off not knowing this.

| Part | Weight | What it measures |
|---|---|---|
| Corroboration | 0.20 | Independent source families among the topic's items (HN, Reddit, GitHub, HF, papers, RSS blogs), not counting HN/Reddit reposts under 50 points and 20 comments: `min(families − 1, 4) / 4`. X and Bluesky posts are not topic members; they count through Discussion |
| Discussion | 0.20 | Credible voices kept by the voice filter (summed credibility), or HN/Reddit comment volume, saturating: ~3 strong voices or ~200 comments ≈ 0.63 |
| Actor | 0.15 | 1.0 for a tier-1 company's own announcement (newsroom, blog, docs, official X account; found in an item's URL or the link an HN/Reddit post points to), 0.75 for tier 2. A repo or model in its org only (no announcement): 0.8 or 0.6. A story *about* a tier-1 company or its leaders (e.g. Jensen Huang) gets 0.7, tier 2 gets 0.5, anyone else 0.3. User content on company hosts (chatgpt.com/share, community forums, Google Docs, app stores, GitHub issues) is never first-party |
| Event | 0.15 | launch 1.0, security 0.9, product change (shutdowns, price hikes) 0.85, policy 0.8, drama (including layoffs and big departures) 0.7, research 0.7, open source 0.7, funding 0.7 (1.0 at $1B+), other news 0.5, evergreen 0.2 (Ask/Show/Launch HN, how-tos, tutorials, essays, listicles; their total is also ×0.7). The rule matching earliest in the headline wins; security beats launch. A tier-1 company's own announcement whose summary has no event verb ("Anthropic's new flagship model") is a launch; its own how-to or tips post is plain news |
| Attention | 0.20 | Today's heat / 100 |
| Substance | 0.10 | A primary source: the company's own post, a paper, a repo or a model |

`importance = 100 × base × freshness`. Freshness halves at a rate set by event type: drama and other news 24h, launch, open source and product change 48h, research and funding 72h, policy and security 96h, with a floor of 0.25. Age counts from the start of the current burst (the earliest activity in the last 36h), so a long-lived topic that gets a real launch today is fresh again. Repos and models are re-fetched every run, so their fetch time never counts as activity.

**Must-know** (at least 80): a tier-1 company's own announcement of a launch or security event, posted in the last 72h, confirmed by an independent source that people engaged with, and noticed now (heat 45+, fresh discussion, or 3+ families active in the last 36h). A tier-1 launch or security story seen only through coverage, a partner's page or the company's repo gets a floor of 75 when coverage is broad and active. Rumours ("reportedly", "is said to", "will launch", "plans to release") are never must-know; a hedge in the "why it matters" clause ("which could reshape coding") is not a rumour.

**Other floors.** A tier-1 company's own post (a report, a pricing change, a funding round) that someone else picked up stays at 50+ for 72h, after the 24h heat window has moved on. A security, launch or policy story that everyone is discussing (huge discussion, heat 70+) gets 70+ whoever it is from, so a Cloudflare or GitHub outage ranks near the top.

**Drama and small creators** (anjali, Dec 12): industry drama involving major companies or people is news and ranks well. Low-signal drama ranks low through the other parts: no major actor, few sources and thin discussion. Small creators whose posts break out pass the voice filter (`voices.breakout_reach`). They raise a topic's Discussion through the Signal's credible voices and show on the breakout rail. They don't add a source family, because X posts aren't topic members.

**Checking it:** `jobs/tests/test_importance.py` replays a realistic day. The order must be big-company launches, then major-figure drama and real research, then loud noise. `scripts/importance_backtest.py` (Actions: importance-backtest) ranks stored past days by heat and by importance side by side.
