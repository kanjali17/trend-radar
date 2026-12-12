# Signal: a doomscroll filter for tech X

Dec 12, 2026. The owner's brief: make Trend Radar 10x more useful, connect the X API, and turn it into a first-round screen of public sentiment in tech that keeps only genuine, credible voices. It should work like a filter for doomscrolling, and it should feel good enough to come back to every day.

## The promise

> We read tech X so you don't have to. Three minutes a day, then you're caught up.

Every screen answers one more question than the Radar does today: **what do the people who build this actually think?**

## What changes for the user

1. **The Signal (new home).** A finite, ranked feed of today's trends. Each card shows:
   - the trend and its verdict, as today;
   - a **builder mood bar**: positive, mixed and skeptical shares of credible posts, weighted by credibility;
   - the best credible bullish post and the best skeptical one, each with a role badge (Researcher, Engineer, Founder, AI lab) and a "why we kept this" line (for example "Links a primary source · On 400 curated lists");
   - a mood shift chip when sentiment moved more than 15 points since yesterday ("Mood flipped: 64% → 31% positive").
2. **"You're caught up."** The feed ends. A receipt shows what the filter did: "We read 1,284 posts. 61 made the cut. Dropped: 412 engagement bait, 380 low-credibility accounts, 290 off topic, 141 duplicates." It also shows the time saved and a daily streak. This is the hook: the product ends the scroll instead of extending it.
3. **Tech mood today.** One line at the top: overall mood across all trends, plus the biggest mover.
4. **Trend page: "What builders think".** The mood bar over 7 days, every kept post grouped by stance, a "who's talking" breakdown by role, and the receipt for that trend.
5. **Return loop.** Builds on what exists (since last visit, follows, brief, RSS): a streak for days caught up, and a follow alert when a followed trend's mood flips.

## How the filter works (jobs/voices.py)

Rules first, model second. Rules are free, testable and explainable on the post.

| Check | Drops |
| --- | --- |
| Spam patterns, more than 4 hashtags | airdrops, "link in bio", promo codes |
| Engagement bait | "like + follow", "comment X and I'll DM you", "nobody is talking about this" |
| More than 2 cashtags | stock and coin pumping |
| Account younger than 90 days | throwaways |
| Credibility below 0.5 (HN: under 500 karma with no source) | big accounts with no role, follow farmers, low-karma HN accounts |
| Hype words with no numbers, no source and under 200 chars | "insane, game changer 🤯" |
| Under 60 chars without a source | "this 👆" |
| Doesn't mention the topic | off-topic matches from search |
| Same text as a kept post | copypasta; the more credible copy stays |

Credibility (0 to 1) comes from role in the bio (researcher and engineer count most), how many curated X lists the account is on, follower count with a follow-farming penalty, verified organizations, account age, HN karma, and a primary-source link. Popularity alone never clears the bar. A short allowlist of labs and official accounts skips the account checks.

After the rules, one cheap LLM call per trend labels each kept post's stance (positive, mixed, skeptical, neutral) and must quote the post. Mood is the credibility-weighted share of each stance.

## Data and cost

- **X API, pay-per-use** (no tiers anymore): $0.005 per post, $0.01 per user. Daily, for the top 8 trends, 25 posts each, sorted by relevancy, no retweets or replies, English. Authors are looked up separately and cached for 30 days, so repeat voices cost nothing. About $40 a month. The lean setting (top 5) is about $25. The existing `MONTHLY_BUDGET_USD` cap stops paid calls.
- The hourly breakouts job stops running its own X search (that alone would cost about $9 a day). Breakout candidates come from the posts the Signal job already bought.
- **Free fallback.** The same filter runs on HN comments (karma and account age from the HN API) and Bluesky, so the Signal works before the X key exists and keeps working if the budget runs out.

## Build order (one small PR each)

1. Voice filter and this plan. Pure functions and tests.
2. Schema (`x_authors`, `signal_posts`, `topic_mood`, `signal_runs`) and the X per-topic search with author cache, tested against saved responses.
3. Stance labelling and mood aggregation, the daily `signal` job, and the breakouts change. HN comments feed it from day one.
4. Signal feed UI: mood bars, best two posts, caught-up receipt, streak.
5. Trend page section and mood-flip follow alerts.
6. Visual overhaul pass and QA on the live site at 375px and desktop.

## Rules this keeps

No source, no sentence: every post shown links to the original. Stance labels without a post are dropped. No scraping, only the official X API. No paid calls in tests or CI.
