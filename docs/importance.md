# Importance: how Trend Radar decides what news matters

Research: [/mnt/project-files/trend-radar/importance-ranking.md] (Techmeme, Google News, HN, Artifact, newsroom news values). Code: `jobs/importance.py`, `jobs/actors.py`.

Heat says how much louder a topic is today than last week. It can't tell a loud joke app from a quiet launch that changes your work, and it doesn't know who is speaking. Importance asks whether a builder would be worse off not knowing this.

| Part | Weight | What it measures |
|---|---|---|
| Corroboration | 0.20 | Independent source families (HN, Reddit, GitHub, HF, papers, company blogs, X): `min(families − 1, 4) / 4` |
| Discussion | 0.20 | Credible voices kept by the voice filter (summed credibility), or HN/Reddit comment volume, saturating: ~3 strong voices or ~200 comments ≈ 0.63 |
| Actor | 0.15 | 1.0 for a tier-1 company's own channel (site, blog, official X, GitHub or HF org), 0.75 for tier 2. A story *about* a tier-1 company or its leaders (e.g. Jensen Huang) gets 0.7, tier 2 gets 0.5, anyone else 0.3 |
| Event | 0.15 | launch 1.0, security 0.9, policy 0.8, drama 0.7, research 0.7, open source 0.7, funding 0.7 (1.0 at $1B+), other news 0.5 |
| Attention | 0.20 | Today's heat / 100 |
| Substance | 0.10 | A primary source: the company's own post, a paper, a repo or a model |

`importance = 100 × base × freshness`. Freshness halves at a rate set by event type: drama 24h, other news 36h, launch and open source 48h, research and funding 72h, policy and security 96h, with a floor of 0.25.

**Must-know:** a tier-1 company's own launch or security news, confirmed by at least one independent source within 72h, scores at least 80, so it tops the feed straight away.

**Drama and small creators** (anjali, Dec 12): industry drama involving major companies or people is news and ranks well. Low-signal drama ranks low through the other parts: no major actor, few sources and thin discussion. Small creators whose posts break out pass the voice filter (`voices.breakout_reach`).

**Checking it:** `jobs/tests/test_importance.py` replays a realistic day. The order must be big-company launches, then major-figure drama and real research, then loud noise. `scripts/importance_backtest.py` (Actions: importance-backtest) ranks stored past days by heat and by importance side by side.
