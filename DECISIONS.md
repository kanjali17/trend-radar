# Decisions

A dated log of choices someone might later ask "why?" about. Newest entries go at the bottom. When a decision changes, add a new entry that points back at the old one instead of editing it.

## 2026-12-08: Postgres connection string for the jobs, not the service-role REST key

The jobs connect with `SUPABASE_DB_URL` (session pooler) so each cluster-and-score step commits in one transaction. The web app still reads with the anon key through read-only RLS policies.

## 2026-12-08: Clustering threshold 0.70 and link keys

0.70 came from a sweep over live data (`scripts/tune_cluster.py`). Items that link to the same GitHub repo, arXiv paper or HF model always merge, whatever their text similarity.

## 2026-12-09: Free sources first, paid xAI and X off

Gemini's free tier writes explainers and claim checks, HN comments supply the takes, and breakouts come from HN and Bluesky. The paid xAI X Search and X API code stays in the repo behind its own keys and is off unless those keys are set. Monthly cost is about $0.

## 2026-12-10: Only papers, repos, docs and model cards can back a verdict

An HN or Reddit thread can be the "origin" of a topic, but it is not evidence. A legit-check verdict other than "Too early" needs a row that cites a primary source.

## 2026-12-10: Heat decays with age, and arXiv plus HF papers count as one source

The spec's heat formula let a 3-day-old topic tie a fresh one, and a paper that appears on both arXiv and HF Daily Papers counted as two independent sources. Heat is now divided by `(age_hours + 2) ** 0.3`, arXiv and HF papers share one source family for the multiplier, and paper-only topics get × 0.6. Visibility (`source_count >= 2`) is unchanged.

## 2026-12-10: One citation rule shared by every page

`presentExplainer` and `presentClaimCheck` in `apps/web/lib/citations.ts` decide what a topic or breakout shows. The Radar, the Trend page, the breakout rail and the Breakout page all use them, so a badge can never say "Verified" on one page and "Too early" on another.

## 2026-12-10: LLM names for topics, with rule names as the fallback

Rule-based names gave "theta" and "iDroid". The trends job now asks the free LLM for a name, a one-liner of 90 characters or less, a category and whether the topic is relevant. Off-topic topics are hidden through the `hidden` column and RLS. With no key, or when the LLM is down, rule names stay.

## 2026-12-10: Supabase pg_cron starts the workflows

GitHub's `schedule:` trigger dropped most runs (2 of about 12 trends runs in 36 hours). Vercel's free cron runs once a day at most. Supabase's `pg_cron` and `pg_net` are free and already in the project, so they call `workflow_dispatch` on the same schedules. The token lives in Supabase Vault. GitHub's own schedules stay as a backup. The setup is a script run by the `cron-setup` workflow rather than a migration, so a failure there can never block the jobs.

## 2026-12-10: A Gemini outage is not a failed run

When the LLM is rate-limited or down, the explainer pass stops at the first failure and the job stays green with a warning. The next run picks the topics up. A bad key (HTTP 4xx) still fails the job.

## 2026-12-10: Agents merge their own PRs

Agents merge their own PRs once CI is green and a separate review and QA pass, without asking the owner first. The owner asked for this, following the team rules of the Recall project.

## 2026-12-10: "Matters to", the Skip reason, glossary definitions and claim summaries cite sources

These four generated fields were shown with no citation, which broke the hard rule that every generated sentence cites a stored source. They now carry source ids end to end: `explainers.affects_source_ids`, `explainers.action_source_ids` (backs the Skip reason), a `source_ids` array on each glossary term, and `breakouts.claim_summary_source_ids` (migration 0008). The jobs drop any of them whose ids are not all stored sources, and a Skip whose reason is dropped loses the action. The web app applies the same rule in `lib/citations.ts`, and rows written before 0008 (null or missing ids) count as uncited, so they are hidden rather than shown bare. The explainer job regenerates those old explainers within its usual top-10 cap, picking them by `affects_source_ids is null`; new rows always write an array, never null. A claim summary that falls back to the post's own title cites the post.

## 2026-12-10: A daily brief page and an RSS feed instead of email

`/brief` shows the top 5 cited trends grouped by category, and `/feed.xml` carries the top 10 (`?category=` filters). Both read the same `presentExplainer` output as the Trend page, so a sentence with no stored source never reaches the brief or the feed. RSS needs no accounts, which keeps v1 inside the "no accounts" rule while still giving people a reason to come back daily.

## 2026-12-10: "Since your last visit" uses a 1-hour gap, and follow badges a 15-point heat change

A visit counts as new after more than 1 hour away, so reloading during a session never resets the comparison. A followed topic gets a badge when its heat moved more than 15 points (the same threshold that triggers a new explainer) or its verdict changed. Everything stays in localStorage, and nothing renders on the server, so there are no hydration mismatches.

## 2026-12-12: The Signal: a rules-first voice filter, then a model for stance

The owner asked for a first-round screen of tech sentiment on X that keeps only genuine, credible voices, like a filter for doomscrolling (plan: docs/signal-plan.md). `jobs/voices.py` decides keep or drop with plain rules (spam, engagement bait, promo, new accounts, credibility below 0.5, hype with no detail, too short, off topic, duplicates) because rules are free, unit-tested and explainable on every post ("Links a primary source · Researcher"). Popularity alone never clears the credibility bar: role in the bio, curated X lists, verified organizations, account age, HN karma and a primary-source link count; follow farming counts against. A short allowlist of official lab accounts skips the account checks. The model only labels the stance of posts the rules already kept.

## 2026-12-12: One daily Signal run buys X posts; breakouts stop their own X search

`jobs/run_signal.py` runs daily for the top 8 trends: HN comments (free) plus 25 X posts per trend when `X_API_BEARER_TOKEN` is set. Authors are looked up separately from search and cached for 30 days in `voice_authors`, so a repeat voice costs nothing. Expected cost is about $40 a month; `MONTHLY_BUDGET_USD` and `SIGNAL_RUN_CAP_USD` (default $2.50) stop paid calls, and the X console spend cap is $50. The hourly breakouts job's own X search would cost about $9 a day, so it now runs only with `X_BREAKOUTS=1`. Stance comes from one LLM call per trend that must quote the post; a label whose quote isn't in the post is dropped and doesn't count toward the mood. Mood is the credibility-weighted share of each stance.

## 2026-12-12: Lab blog RSS is a source, and a shared link URL ties items together

GPT-6.3 Astra had 1.3K points on HN and never reached the Radar. A closed-model launch has no repo, model card or paper, and Reddit answers 403 to the job, so HN was its only source and the two-source rule hid it. The spec already lists lab blogs as the "where it started" source, so `jobs/fetchers/rss.py` reads a config list of feeds (`RSS_FEEDS` in `jobs/config.py`, last 72 hours). A new `url:` link key (host, path and any query parameter that names the page, so `youtube.com/watch?v=` links stay apart; no scheme, `www.`, tracking parameters or trailing slash; home pages and repo, paper and model links excluded) puts a lab's post in the same topic as the HN or Reddit story that links to it. The two-source rule is unchanged: a blog post on its own stays hidden. Only lab blogs are in the list for now: a dry run with Simon Willison's feed added made a visible topic out of his own Datasette posts, which is not news. Add newsletters one at a time and check a dry run first.

## 2026-12-12: "From the labs" reads official company accounts daily; personal picks stay on the device
- **Why:** anjali wants big-company news (Anthropic, OpenAI, Google, Meta, Apple, Microsoft, Nvidia, ...) never missed, even before it becomes a multi-source trend.
- **What:** the daily Signal job makes one X search, `from:` a fixed list of official accounts (jobs/labs.py), at most 40 posts a day. These are primary sources, so they skip the voice filter, and only near-empty posts are dropped. Worst case is about $0.36 a day, run before the per-topic searches so the run cap never squeezes it out.
- **Personalisation:** readers pick companies (and interests) in the browser (localStorage), as the spec's no-accounts rule for v1 requires. The X key is the app's server credential and is not tied to anyone's timeline, so every visitor sees the same filtered data, sorted and filtered by their own picks.
- **Not chosen:** accounts for syncing picks across devices. Out of scope for v1, and they can be added later without changing the data.

## 2026-12-12: Small creators who break out count; X breakouts once a day
- **Why:** anjali pointed out that small accounts sometimes post things that travel far (a math result from a little-known account) and must not be filtered out.
- **Signal filter:** a post passes the credibility bar if it has at least 1,000 likes, real conversation (reposts plus replies at least 2% of likes, which bought likes rarely have), an author with some audience (100+ followers or a curated list), and engagement at least 10x their usual reach (the rail's baseline: max(1% of followers, 50)). It counts at a lower weight (0.35) in the mood. Content checks and the new-account rule still apply.
- **Breakouts:** the X search runs once a day: the first run at or after 14:00 UTC that hasn't fetched since then (repo variables X_BREAKOUTS and X_BREAKOUT_HOURS). Duplicate dispatches don't pay twice and late ones still run. The query covers tech in phrases ("AI chips", "tech startup") and allows text-only posts. An X error no longer stops HN and Bluesky breakouts.
- **Budget:** Signal topics go from 8 to 6 to pay for it. Estimate per month: Signal about $25, labs about $6, breakouts about $11, roughly $42 in total under the $50 X cap.

## 2026-12-12: Company newsrooms and tech press are sources; sites with no feed are read from their sitemap

The owner asked that big-company tech news is never missed, Anthropic included. `RSS_FEEDS` now covers OpenAI, Google DeepMind, Google AI, Hugging Face, Mistral, Meta, Microsoft, Apple (newsroom and ML research), NVIDIA (blog and developer blog), AWS (ML and news blogs), TechCrunch, The Verge and Ars Technica. Anthropic and xAI publish no feed, so `SITEMAP_FEEDS` reads their sitemap, keeps news pages changed in the last 72 hours (at most 8 per site), and takes the title, description and publish date from each page's meta tags. The HN keyword filter now also lets through big-company, platform, chip and security stories, and the naming prompt counts tech-industry news as relevant. The two-source rule is unchanged: a press or newsroom post alone stays hidden until another source covers the same story. A dry run on live data made 32 visible topics, including an Anthropic risk report (sitemap + HN) and a Windows vulnerability (Ars + HN).

## 2026-12-12: Tech press is its own source, "news", and never evidence

TechCrunch, The Verge and Ars Technica were stored as `rss` with the company blogs, so a launch covered by both a company post and the press counted as one source, and a press article was treated as primary evidence in the legit check. Press and aggregators (now also Techmeme and Lobsters) are stored as `news`: a separate source for the two-source rule, shown under "Best discussions" with the outlet's name, and never used to back a verdict. Migration 0011 drops the press rows already stored as `rss` so one article isn't counted twice; the next run fetches them again.

## 2026-12-12: Prerender the trend and breakout pages people open

On the live site the Radar, Brief, Signal and Scorecard pages were already static (50-150 ms for the whole page), but `/t/[slug]` and `/b/[id]` were partial prerenders: Vercel sent the shell and a function resumed the render on every request, 200-650 ms for the whole page even on a cache hit. `lib/static-params.ts` lists the top 40 visible topics and the last two days' top 30 breakouts as `generateStaticParams`, for the full pages and the side-panel intercepts, so those become static ISR pages (revalidated every minute, like the data they read) and a Radar link prefetches the whole page. Unlisted pages behave as before. A local production build against a mock database with 150 ms per query went from 576 ms to 42 ms on a first visit and from about 25 ms to under 3 ms after it. Cache Components needs at least one param, so with no database the list is one placeholder that renders "not found". The build never needs the database: if a page's data fails to load at build time, `components/loaders.tsx` calls `connection()` so that page falls back to the old partial prerender instead of failing the deploy.

## 2026-12-12: Paid spend is written per call, and the cap re-reads job_runs

**Choice:** `Budget` takes a `JobRunsLedger` that adds each call's cost to the run's `job_runs` row on its own
autocommit connection, and `can_spend` re-reads month-to-date spend before every paid call.
**Why:** a TLA+ model (formal/Budget.tla) showed the cap could be passed without bound: jobs in different
concurrency groups each read spend once at start, and a run killed by its Actions timeout never wrote its spend.
With the ledger, TLC finds no state where spend passes the cap by more than one call per running job, plus one call per run killed after the provider billed it but before `record()` ran (in the old design a killed run lost its whole spend).
**Trade-off:** one extra database connection per job, and a small query before each paid call.

## 2026-12-12: Every fixed bug gets a property test that fails on the pre-fix code
- **Why:** anjali asked for every bug we have fixed to become a property test, so a later change (or a sibling thread deleting code) can't quietly bring one back.
- **What:** Hypothesis tests in `jobs/tests/props/` and fast-check tests in `apps/web/lib/*.props.test.mjs`, one per bug, each pinning the review's reproducer as an explicit example. Hypothesis runs derandomized with 200 examples (`ci` profile) so CI is repeatable; `HYPOTHESIS_PROFILE=thorough` searches harder locally. CI needed no new steps: pytest and `npm test` already pick the files up.
- **Rule from now on:** a bug fix adds a property test that fails before the fix. Catalogue and the bugs that can't be properties: docs/reviews/2026-12-12-bug-properties.md.

## 2026-12-12: Cut what a tech learner doesn't need

**Choice:** remove the Scorecard page, the Brief page, the trend page's "Key takes" and "Who's talking" bar, the onboarding tour, and the Timeline when it has a single event. Keep the Radar, Signal, trend pages (What is it, Explain like I'm new, glossary, Should I care, Is it real, What builders think, Sources), the breakout rail and page, My concepts, follow, search, interests and the RSS feed.
**Why:** the owner asked for a sweep from the point of view of someone into tech who wants to learn, cutting anything not clearly useful. The Scorecard grades our own verdicts and stays empty until 30 days of data exist. The Brief repeats the Radar. Key takes repeat "What builders think" with fewer posts. The tour explained two badges that already explain themselves. A one-event timeline says nothing the header doesn't. This overrides the spec's Scorecard (Phase 5) and the Brief; the weekly scorecard job keeps logging verdicts, so the page can return once there is history worth showing.

## 2026-12-12: Batch the trends job's writes

`PostgresStore.apply` made two or three database round trips per topic (insert or update, snapshot, memberships), so a run that touched 870 topics spent most of its database time waiting on the network to Supabase. It now sends one pipelined `executemany` per statement (psycopg pipelines these, and `returning=True` hands back the new topic ids in order). The same transaction and the same rows, just fewer round trips. Replaying the 12 December dry-run data (3,765 items, 3,561 topics) against a local Postgres behind a 40 ms round-trip proxy: first run 454 s → 12 s, rerun → 10 s.

## 2026-12-12: Each news outlet is its own source

The golden-set recheck found big press stories, such as Jensen Huang's second day in Congress, covered by The Verge, CNBC, Wired and Techmeme but by no HN thread. They stayed hidden because all press shared the one `news` source. `score.source_family` now counts each outlet separately (`news:<article host>`), so two outlets reporting the same story make it visible. A Techmeme entry counts as the outlet it links, so it plus the Verge article it points at is still one source. (A Lobsters item already links the article itself.) Every HN thread still counts as one source, and so do all of one company's own feeds (AWS ML blog and AWS What's New together count once). The same blog run also adds The Register, Wired, CNBC Tech, Bloomberg Technology and 404 Media, plus the Google, AWS What's New and Mozilla newsrooms.

## 2026-12-12: Lead with the Morning Edition

Radar uses the first cited summary and links its sources beside the headline. Rank reflects importance while the verdict describes evidence. Interest setup lives under For you so the story fits on the first phone screen. Direct, related and breakout-linked topics now apply the same two-source minimum as the index. The live audit covers Signal and search in place of the retired Brief and Scorecard.

## 2026-12-12: Study cited terms and put evidence before reaction

Use up to three ranked stories with a cited glossary term so each step has something to learn. Reuse the existing concept store. The evidence file puts primary sources first without renumbering citations. Signal puts builder comparisons before company posts. Breakout checks precede reach.

## 2026-12-12: Make the next decision visible

Show one complete sentence from the first cited summary block, retain all its references and include the separately cited audience when available. On phones, move the illustration beside the section label. The reading panel retains the full summary. The [alternating comparison](docs/reviews/2026-12-12-edition-benchmark.md) found less scrolling in the saved edition and no conclusive speed change.

A fresh reviewer saw only the revised phone capture and answered:

> Trend Radar is a morning briefing for catching up on AI and technology news and following topics you care about. The lead story is GPT-6.3 Astra, which the page describes as OpenAI’s new flagship model for complex professional work.

## 2026-12-12 · Keep the front page common and the shortlist private

Keep the editorial lead and visit baseline in public rank order. Build up to three additional morning picks in the browser, with a visible reason for each. Save means read later while a story is in the feed. Follow retains its existing change tracking.

Recall is optional. Use a local CLI helper to suggest labels from repeated browser matches. Each import requires explicit selection. The web client never needs a Recall token or database access. See the [personal briefing review](docs/reviews/2026-12-12-personal.md).

## 2026-12-12 · Since

Since is the product name. Radar remains the main view. Preserve existing links, RSS endpoints and local storage keys. Recall ignores the app’s titles while allowing other pages containing the word “since”.

## 2026-12-12: Actively exploited flaws in major products get a floor

**Choice:** a security story whose subject is a tier-1 company and whose text says the flaw is under active attack ("actively exploited", "in the wild", "mass exploitation", "zero-day") scores at least 45 for 48 hours. "Windows" followed by vulnerability, flaw, zero-day, exploit, bug, patch or security now counts as Microsoft.
**Why:** after the per-outlet source change, the golden recheck showed the critical Windows mass-exploitation story visible but ranked 51st of 98: one Ars article and an 18-point HN thread, so attention and discussion were near zero. Anyone running Windows servers needs it that day. With the floor it ranks 7th; the golden eval and all invariant tests still pass, and a plain Windows bug or an unknown product's zero-day gets no floor.

## 2026-12-12: HN threads count once per site they link

The golden-set recheck after PR 45 still found stories carried only by HN, such as the TRACE Act (five threads about articles on different sites) and IBM's HashiCorp incident (three threads). Every HN thread shared the one `hn` source, so they stayed hidden. An HN link post now counts as `hn:<linked site>`, the same publisher rule that news outlets follow: two threads about articles on two different sites are two sources, a resubmission of the same site is one, and text posts (Ask HN, Show HN) share one. A thread with under 50 points and under 20 comments (the importance floor for reposts) never adds a second source. An HN thread plus the article it links still counts as two, as before. Grouping was also checked: MiniLM puts Jensen Huang's Congress stories from TechCrunch and Wired at 0.57 cosine, below the stories about his salary (0.84 between outlets), so lowering the 0.70 threshold would merge different Huang stories; the threshold stays.

## 2026-12-12: Reader accounts with Supabase Auth; picks sync to the account

**Choice:** readers can sign in with GitHub, Google or an emailed link (Supabase Auth, PKCE, all in the browser). Everything the app kept only in localStorage (interests, follows, concepts, picked companies, saved stories, stack, accepted Recall labels, visit and "seen" state, Signal reads) now also lives in `user_state` (migration 0013), one row per reader per key, readable and writable only by that reader (row level security, tested in `jobs/tests/test_user_state_rls.py`).
**How:** localStorage stays the copy the page renders, so signed-out use, offline use and static pages work as before. `lib/sync.ts` saves each change half a second later, pulls the account's copy on load and when the tab comes back, and keeps unsaved keys pending across reloads. The first sign-in on a browser merges what is there with the account (`lib/merge.ts`: lists are joined, the newer visit wins, nothing picked on either side is lost). Signing out clears the synced keys from the browser.
**Why:** the owner asked that each person has their own account and that everything is saved to Supabase. Keeping the browser copy avoids rewriting every component and keeps pages static on Vercel Hobby.
**Sign-in methods:** the sheet asks Supabase which providers are on and shows only those, so nothing breaks before setup. GitHub first because the readers are developers. Email needs a custom SMTP sender: Supabase's built-in sender only mails the project's team members, and new free projects can't edit templates without one. Setup steps: docs/accounts.md.
**Overrides:** the spec's "no accounts in v1" and "store follow/interests/concepts in localStorage".

## 2026-12-12: For you follows importance; a match boosts a story by at most ×1.5

**Choice:** For you and the morning brief order matches by importance × (1 + 0.5 × match strength), where a follow, a direct pick or a change since the last visit counts fully and weaker hints (saved, Recall label, similar tags) count less. Must-knows come first. `lib/foryou.ts`, with a property test that a story more than 1.5× as important is never placed below a match.
**Why:** For you sorted by match type first, so a followed 30-point story sat above a 70-point launch that matched a weaker hint. The plan in importance-ranking.md says interests reorder but never lift a weak story over a strong one. The All list keeps the public order for everyone, as decided earlier today.

## 2026-12-12: Recall picks stay, because Recall only chooses among stories that already cite sources

**Question:** should Recall (the ReCall screen-history project) shape the feed, given every sentence must cite a source?
**Answer:** yes, in its current form. Recall never adds content: the local helper turns history into allowlisted labels such as `python`, the reader accepts them by hand, and the labels only pick and order stories from the Radar, which already passed the two-source rule and the citation checks. A signed-in reader's accepted labels sync to their account; Recall history never leaves their Mac. If Recall ever suggested stories or wrote text of its own, it would need the same citation rule, and we would drop it instead.

## 2026-12-12: Email sign-in links use the implicit flow

**Choice:** the browser auth client uses Supabase's implicit flow instead of PKCE, and the sign-in sheet no longer offers a 6-digit code.
**Why:** with PKCE an emailed link only works in the browser that asked for it. Opened from a phone's mail app or another browser, it landed with `?code=` and silently did nothing (reproduced on a local Supabase). With the implicit flow the session comes back in the URL fragment, which no server sees; `lib/account.ts` reads it and replaces the history entry (the client's own URL detection added a new entry and left the tokens one Back press away, found in review); the same link now works on any device. The code box is gone because Supabase's default template, the only one this project can use without a custom SMTP sender, has no code in it. An expired or reused link now says so in plain words.
**Also:** the project's Site URL was still `http://localhost:3000`, so every email link pointed at localhost. It is now the live site, with the live, preview and local URLs allowed as redirects.

## 2026-12-12: Big tech creators on X are a trend source

- **Why:** anjali asked to use X posts heavily and follow big creators for trending news. Until now X only fed the Signal page, "From the labs" and one breakout search a day, so what builders and reporters were saying never helped a story reach the Radar.
- **What:** `jobs/creators.py` keeps a list of about 50 builders, founders and reporters (Karpathy, Simon Willison, swyx, Demis Hassabis, Kara Swisher, Casey Newton, Mark Gurman and others). `jobs/run_creators.py` runs before the trends job and makes one official X recent search (`from:` one group of accounts, no reposts or replies) at each listed UTC hour, rotating through the groups. Posts are stored as `items` with source `x`, and their links become link keys, so a creator post that links a launch joins that launch's topic.
- **Rules kept:** all X posts are one source family, so creator posts alone (one or twenty) never make a topic visible; a creator plus HN, press or a company post does. Creator posts show as "Notable posts on X" and can be cited as takes, but are never evidence for a verdict and never the origin. A post counts only if its author is on the list and has 20,000+ followers, so a wrong or squatted handle is dropped.
- **Cost:** default 3 searches a day x 10 posts (repo variables `X_CREATOR_HOURS`, `X_CREATOR_POSTS`; `X_CREATORS=0` turns it off) is about $5 a month plus about $0.50 of cached profile reads, which keeps the X total near $47 under the $50 console cap. Each run has its own spend cap and goes through the shared monthly budget. 3x the volume (30 posts a search) is about $14 a month, so the console cap would need to be about $60.
- **Review fixes:** X and Bluesky posts are one "social" family, so posts on two networks still don't show a topic. A post gives a link key only when it links exactly one thing (a roundup would bridge unrelated topics), and subscribe or newsletter links never count. Social posts never set a topic's event type or category (their chatty titles read as evergreen) and never count toward the scorecard, which re-measures with free sources.
- **Also:** the breakout job's "already searched X today" check now ignores creator posts, so the creator feed can't make it skip its daily search.
- **Not chosen:** reading creators' home timelines or Lists with a user sign-in (needs an OAuth sign-in from anjali and isn't clearly cheaper), and any scraping.

## 2026-12-12: Creators' own blogs and newsletters are read for free

- **Why:** the creator feed on X costs money per post, and many of the same people publish a blog or newsletter with a free feed.
- **What:** `CREATOR_FEEDS` in `jobs/config.py` (Simon Willison, Latent Space, Interconnects, One Useful Thing, Ahead of AI, Platformer, Stratechery, Big Technology) is read with the press feeds and stored as `news`, so posts show under Best discussions and are never evidence.
- **Rule kept:** a creator's blog counts in the same "social" source family as X and Bluesky posts. An earlier dry run with Simon Willison's feed as a company blog made a visible topic out of his own Datasette posts; now a creator's blog plus their posts is still one source, and a topic needs HN, press, a company post or a primary source as well.
- **Checked:** a dry run on live feeds (Actions run 49039203840) read all eight; Import AI and Marcus on AI were dropped because substack.com subdomains answer 403 to the job. No creator blog made a topic visible on its own (23 visible topics, none from creators alone).

## 2026-12-13: A legit check must be checked against the primary source when one exists

- **Found:** the Dec 13 citation audit (Actions run 49044200883) had 5 of 17 explainers at "Too early", including the top must-know (OpenAI's GPT-6.3 Astra). In 4 of the 5, the company post, model card or repo was in the sources, but every legit row cited only HN comments, so the "no verdict without primary evidence" rule forced "Too early" on a confirmed launch.
- **Choice:** the numbered source list marks primary sources `EVIDENCE`, and the prompt says each row's finding must cite one. If the model still cites no evidence source while one exists, the job asks once more, naming the evidence numbers. A second miss keeps the reply and the verdict stays "Too early". A "Too early" explainer is also regenerated once it is 12 hours old if the topic has a primary item (repo, model, paper or company post) to check against; a topic with none is not retried.
- **Not chosen:** relaxing the rule so comments can back a verdict, or dropping rows that cite only comments (they still show what people claim; the rule already keeps them from backing a verdict).
- **Cost:** Gemini free tier; at most one extra call per explainer, and at most the top 10 topics are re-checked every 12 hours.

## 2026-12-13: Explainers and LLM names follow the Radar's order

**Choice:** the explainer job's top 10 and the LLM naming queue are picked by importance, then heat, instead of heat alone. Naming runs before this run's importance scores, so it uses the previous run's; a brand-new topic waits at most one run (3 hours) for its LLM name.
**Why:** the Radar has ranked by importance since Dec 12, but both jobs still took the hottest topics. A tier-1 company's own post that importance floors at 40 to 80 while its heat is near 0 could sit in the Radar's top 10 with no "What is it?" and a rule-based name. The Signal job still picks by heat: its credible voices feed importance's Discussion part, and picking by importance there would let a topic's own Signal coverage keep it on top.

## 2026-12-13: A tier-1 AI lab's own launch shows before a second source picks it up

**Choice (anjali, on the decision card):** a topic is visible with one source when that source is a tier-1 AI lab's own launch, security or policy post from its flagship channel: openai.com, anthropic.com and claude.com, deepmind.google, blog.google/technology/ai, and x.ai with its spacexsi.com/news channel (`jobs/importance.py`, `official_post`). Meta is left out because its only feed is the about.fb.com newsroom, which is mostly Facebook and Instagram product news. How-tos, tips and year-in-review posts don't count. The topic says "Official post, waiting for a second source" until another source carries it. Once official, a topic stays visible.
**Why:** the two-source rule hid many must-know stories in the golden set, and a lab's own post is the primary source, so "no source, no sentence" still holds.
**Not included:** high-volume company feeds (AWS What's New, GitHub Changelog, the general Google, Microsoft, Apple and NVIDIA feeds), which publish dozens of minor posts a day. Each still needs a second source.
**How:** `topics.official` (set by the trends job) and a generated column `topics.visible = source_count >= 2 or official` (migration 0014). RLS, the jobs and the web app all read `visible`, so the rule lives in one place. `Topic.visible` in Python mirrors it. An official single-source topic can't be must-know, because must-know needs independent confirmation.
**Overrides:** the spec's "Hide topics that appear on only one source until a second source picks them up", for this case only.

## 2026-12-13: a third-party port or quantization is not evidence for a verdict

**Problem:** the hand-check found Cohere Transcribe 2.0 marked "verified" because a legit row cited an unofficial Metal port of the model. Every GitHub repo and Hugging Face model in a topic counted as evidence, whoever published it.
**Choice:** a repo or model whose name ends in a port or quantization marker after the model's name (`Qwen3-8B-GGUF`, `whisper-mlx-4bit`, `transcribe-metal`; also ONNX, Core ML, AWQ, GPTQ, EXL2, 2- to 8-bit, bnb, quantized) and that no known lab owns is still listed as a primary source and can still be the "Try it" link, but it is not EVIDENCE (`explain.is_derivative`). A name that starts with the marker (`mlx-lm`, `onnx-tensorrt`) is a tool or the framework itself and still counts. The "retry a too-early verdict" query in `pick_topics` uses the same pattern, so a topic backed only by a port is not regenerated every 12 hours.
**Effect:** a topic whose only evidence is someone else's port now gets "Too early" until a row cites the original model card, repo or paper.

## 2026-12-13: Breakout claim checks read the page, PDF or advisory a post links to

**Problem:** both hand-checks found breakouts marked "Unverified" while the evidence sat one link away. An HN story's link to an article (a Substack post, a news story) was never read, because `fetch_primary_text` returns `None` for an ordinary page and claimcheck only fell back to reading the page on `""`. A linked bill PDF was skipped because only HTML was read. An Ask HN question with no claim still cost a paid call.
**Choice:** claimcheck reads the linked page whenever the API-based fetch gave nothing, reads the first five pages of a linked PDF with `pypdf` (free, pure Python), and treats government, EU, CVE and vendor-advisory pages (Microsoft MSRC, Apple security notes, Chrome releases, CERT) as primary sources. An Ask HN post with no link skips the LLM call and stays "unverified", which the web shows as a "Question".

## 2026-12-14: Refresh the trends every 10 minutes; make the repo public

**Problem:** the Actions minutes for a private repo ran out on Dec 13 (2,000 of 2,000), so every run was refused and the site stopped updating. The owner also wants fresher stories than every 3 hours.
**Choice:** the owner made the repo public, which makes Actions minutes free (the git history was scanned for keys first; none). Supabase pg_cron now dispatches `trends.yml` every 10 minutes; GitHub's own schedule stays at every 3 hours as a backup. A run takes 1 to 2 minutes.
**Cost:** no new paid calls. The X creator feed and X breakout search buy at most once per listed UTC hour whatever the run count, and a failed creator run is retried after 3 hours, not 10 minutes (`run_creators.RETRY_AFTER`). Explainers run at most every 55 minutes (`EXPLAIN_EVERY_MINUTES`), so a topic whose generation keeps failing is retried hourly instead of 144 times a day; each topic still waits 12 hours between explainers. LLM naming only runs for new topics.
**Velocity:** compared with the latest snapshot at least 3 hours old (`store.VELOCITY_WINDOW`), or a young topic's first snapshot, so ▲/▼ and rising/fading keep meaning what they did at a 3-hour cadence instead of shrinking to near zero every 10 minutes.
**Not changed:** breakouts stay hourly, signal daily.

## 2026-12-14: A launch stays must-know only while people are talking about it now

**Problem:** on Dec 14, GPT-6.3 Astra (announced Dec 11) sat at #1 with heat 0, 24th by current activity. Two rules kept it there. A Simon Willison post on Dec 13 linked OpenAI's announcement, and `_announcement_age_h` counted any linking article as a fresh announcement, restarting the 72-hour must-know window. And "noticed now" counted Signal voices, which the Signal captures for the day's top trends over 3 days, so the leader kept itself noticed.
**Choice:** the announcement's age counts the company's own post and HN/Reddit/X threads that link it. A blog or news article that only links the announcement counts when nothing else does (Anthropic and xAI have no feed), and then the earliest one, so a follow-up post can't restart the clock. "Noticed now" uses HN/Reddit comments from the last 36 hours, without Signal voices. Voices still count toward overall discussion.
**Effect:** a big launch is must-know while it is fresh and discussed, then ranks on its score like everything else. Nothing is pinned.

## 2026-12-14: Every story in the top 50 opens onto real content

**Problem:** only the top 10 got explainers, and a trend's links were saved only with its explainer, so stories 11 and down opened onto "No sourced summary yet" and no links.
**Choice:** explainers now cover the Radar's top 50 (`EXPLAIN_TOP_N`), at most 10 per run (`EXPLAIN_PER_RUN`), missing ones first, so hourly runs fill the top 50 within about 5 hours on the free Gemini tier. With xAI as the provider (paid tokens and X Search) explainers stay at the top 10. Until a story's explainer exists, its page lists the topic's own stored links (headlines, site, date, engagement), from `lib/coverage.ts`. Nothing on that fallback is generated, so the citation rule holds.
## 2026-12-14: "Not interested" hides a story and sinks similar ones, without touching the ranking job

Each radar story has a "Not interested" button. The story disappears for that reader, the next one fills its place, and stories that share its distinctive words (two words, or one in both names, ignoring lab and product names like OpenAI or Claude) move below the rest instead of disappearing, so a wrong match costs a scroll, not a missed story. Must-knows never sink. It's all client-side (`apps/web/lib/hidden.ts`), stored under `tr.hidden` in localStorage and synced to `user_state` for signed-in readers (migration 0015), so the shared ranking stays the same for everyone.

## 2026-12-16: One launch posted on several company blogs is one story

**Problem:** Google posted Lyria 4 on blog.google twice and on deepmind.google, worded differently enough that embeddings split them into two topics, #3 and #5 on the Radar.
**Choice:** a company's own RSS or news post whose headline starts with a versioned product name ("Lyria 4: ...", "Introducing Lyria 4 in ...", "Gemini 3.5 Pro is now available") gets a link key `product:<company>:<name>-<version>[-<edition>]` (`links.product_key`): Gemini 3.5 Pro and Flash stay apart, Gemma 3n is not Gemma 3, and dates or quarters ("December 2025", "Q3 2026") get no key. Coverage never gets it, and neither does a post merely about the product ("Gemini 3 helps students study"), so press roundups can't bridge topics. Existing topics that share such a key are merged each run: the oldest visible topic keeps every item, the others are hidden and lose their centroid so later items can't cluster into them (`pipeline.merge_duplicates`).
