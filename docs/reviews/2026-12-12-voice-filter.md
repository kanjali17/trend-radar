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

# Review: X fetchers (PR 17) and the Signal job (PR 19)

PR 17, 6 findings, all fixed with tests: HN comments were taken oldest first (now HN's ranked order, breadth-first); short model names like o3 were dropped from X queries; keywords like `lang:ja` acted as search operators (now quoted); posts over 280 chars were cut (now read `note_tweet`); HN links were taken from shortened display text (now from hrefs); no retry on 429 and non-UTC start times.

PR 19, 6 findings, all fixed with tests:
1. A rate-limited LLM could push the run past the workflow timeout, so X spend was never written. Spend is now written to `job_runs` after every topic, the LLM is skipped for the rest of the run after one failure, and the timeout is 40 minutes.
2. X spend was lost when X failed partway through a topic. It is recorded in a `finally`, X stops for the rest of the run, and HN voices are kept.
3. The budget was checked once with a 60%-new-authors estimate. It is checked per topic at worst case, and again before buying profiles.
4. Paid X profiles were rolled back with a failed topic save. They are committed right after purchase, and NUL bytes are stripped.
5. A failed LLM rerun overwrote the day's mood with zeros. Labels fall back to the word list instead.
6. `{"labels": 5}` crashed the run. Malformed labels are ignored.

# Review: the Signal page (PR 20)

6 findings, all fixed: posts were read as one 1000-row query across topics (now 25 per topic) and `captured_at` never refreshed on upsert; stale moods from topics that left the top 8 showed as "today" (cards now need a row for the latest run's day, and "prev" is the day before); the streak counted when the end section came into view without reading (now needs every card read); a stray "0" rendered under HN posts with no reasons; the streak skipped a date across DST (now steps by calendar day); quote highlighting broke on whitespace-only quotes and case-changing characters. Tall cards on short screens can now count as read.

# Review: trend page voices (PR 21)

5 findings, all fixed: a failing Signal query threw inside `getTopic` and could empty the trend page, `/brief` and the feed (voices are now optional and logged); mixed and neutral posts had green borders; "prev" was any earlier day, giving false "Mood flipped" pills (now the day before or nothing); an old mood showed as current (now labelled "As of <day>", and the post window is stated); the mood line was spaced by row instead of by date.

## PR 22: Signal banner on the Radar home

Separate review pass (subagent, correctness only):
1. `.card` sat outside any cascade layer, so it beat every Tailwind utility: the banner's gradient and blue border never showed, and existing overrides (hero border, row hover, Onboarding border, InterestsSheet mobile corners) were silently dead too. **Fixed:** `.card` moved into `@layer components`.
2. Banner streams in after the Radar on a cold cache and can push the list down. **Accepted:** `getSignal` is cached for minutes, so this only happens on the first request after expiry.
Fields, caching and the mood-bar animation (including reduced motion) checked and correct.

## First live X run (2026-12-12, run 48946782535)
7 of 8 topics before the $2.50 per-run cap stopped it at $2.18. 314 posts seen (160 HN, 154 X), 99 kept. Every X author was new, so profile reads were most of the cost.
Queries like `"Universal Brain Model" OR Universal OR Brain` and `... OR Cohere OR Transcribe OR 2.0` pulled unrelated posts, and each unrelated author was a paid profile read. **Fixed (PR 23):** `topic_terms` keeps only letter+digit model names (GPT-6.3) and CamelCase names (DeepSeek); plain capitalised words and bare versions are dropped.
Review pass on PR 23 (subagent): 4 findings, all fixed with tests. (1) CamelCase kept broad names like OpenAI, ChatGPT and GitHub, so a `_BROAD` stoplist was added. (2) Possessives and curly apostrophes ("DeepSeek’s") made terms that could never match, so they are now stripped. (3) The topic name kept quotes and brackets that `build_query` removes, so search and screen disagreed. They now share one normalised string. (4) `_mentions` treated hyphens literally while X phrase search ignores them, so "ACE-Music-V1" now matches "ACE Music V1". The same review confirmed that HN comments are not screened by topic terms.

## PR 24: From the labs
Separate review pass (subagent). Budget, error handling, migration, RLS, query length and hydration were checked and found correct. Fixed: (1) a 24h window plus a late cron could leave a gap, so the window is now 26h and posts are upserted; (2) "48 hours" was really a date cut-off of up to 72h, so it is now an exact timestamp; (3) `getLabs` could throw and take down the Signal page, so it now has a try/catch with a short cache; (4) busy platform accounts could fill all 40 slots and push Anthropic or OpenAI out, so there are now two searches of 20 (AI labs, then platforms) at the same total cap; (5) an unreachable empty state was removed.

## PR 26: Small creators who break out, daily X breakouts
Separate review pass (subagent): 6 findings, all fixed with tests. (1) Hour gating could pay twice when two runs landed in the same hour, or skip a day when the run was late. It now runs at or after the hour unless X was already fetched since then. (2) Bare words like "agents", "chips" and "startup" pulled in non-tech posts, so they are now phrases. (3) The rescue was effectively "1,000 likes". It now uses the rail's floor of 50, needs some audience, and needs replies or reposts alongside the likes. (4) Rescued posts weighed as much as credible voices in the mood, so they now weigh 0.35. (5) The settings weren't exposed in the workflow, so they are now repo variables. (6) An X error killed the whole run, so it is now caught like Bluesky.

## PR 27: Importance score (core ranking, reviewed with extra care at anjali's request)
Independent review, round 1: 10 findings, all fixed. The tests were rewritten to match what production stores. (1) First-party detection only read item URLs, so Anthropic and Apple launches seen via HN or Reddit links were missed. It now reads outbound links too, and companies without a feed get a coverage-based must-know path. (2) Any OpenAI or Google blog post or repo push with a dead HN repost got 80+. It now needs an engaged independent source and real attention, and repo pushes are never must-know. (3) Freshness was measured from the topic's first day, which crushed new launches on old topics. Age now counts from the current burst. (4) Regex false positives ("tokens/sec" as SEC, "weekend hack", "exploiting sparsity", "LLM-as-a-judge", "raises questions", "blast radius", "Introduction to", "Proof of concept", "Case study"). The earliest match in the headline now wins, with 30 headline cases in the tests. (5) Drama under-detected: American spelling, feuds, push back, exits/joins, layoffs. Product shutdowns are now their own type. (6) Alias false hits (Meta-learning, Cursor-based, Perplexity-based, Claude Shannon, Vera Rubin, Gemini protocol, Threat Intel, Amazon rainforest, Nikola Tesla, Codex Seraphinianus, "Grok the"). More companies and people were added. (7) User content on company hosts counted as first-party (chatgpt.com/share, community forums, Google Docs, app stores, GitHub issues, personal X accounts). (8) Backtest as-of reconstruction now uses posted time and notes that counts are today's. (9) The docs now say that X posts aren't topic members, so small creators count through voices. (10) Titles are now ranked by engagement, which makes the result deterministic. Rumours are never must-know.

Independent review, round 2 (adversarial scenarios): 11 findings, all fixed, each with a regression test (145 importance tests). (1) Launch summaries without a verb ("Anthropic's new flagship model") scored as plain news; a tier-1 company's own announcement is now a launch, and "release", "is here", "keynote", "new … model/chip" count. (2) Must-know never expired on topics with a company repo, because repos are re-fetched every run; age now ignores fetch time, "noticed" uses the last 36h only, and the announcement must be under 72h old. (3) Minor first-party posts ("5 ways to use Gemini in Chrome", "ChatGPT for Teachers") were must-know; the HN floor is now 50 points, "noticed" is stricter, and a company's own tips post is plain news. (4) The rumour filter dropped real launches with hedged "why it matters" clauses; it now matches only rumour or future-tense launch wording. (5) Versioned model names (GPT-4o, Qwen3, DeepSeek-R1, Llama-3.1-8B, Grok-4) matched no company; the name boundary now allows versions. (6) Tier-1 launches linked through a partner page (Gemma via the HF blog) or the company's repo missed the coverage path. (7) Outages ("Cloudflare is down") were plain news and ranked by luck; outage and incident wording is security, subjects are ordered by position in the headline, and a breadth floor ranks huge stories high whoever they are from. (8) Common words matched companies ("Launch HN … Copilot", "Apple Pie", "Azure Sky", "Gemini Season", "Codex Alimentarius", "Blackwell's", "Rubin's theorem", "The Oracle Problem"), and several event rules misfired ("stock drops", "fired up", "Ruling out", "Banned words", "Open source funding"); all fixed. (9) Ask HN, tutorials, essays and listicles are a new evergreen type that ranks below news. (10) Regex gaps: € and £ amounts, invests, acquire, fines, bans, probes, retirements, "leaves for", Elon Musk, and product names (YouTube, Android, Chrome, Windows, Instagram, WhatsApp, Gmail, RTX, H100, Mac). (11) Corroboration now counts independent families only, and naive timestamps are read as UTC. Also, at anjali's request via the coordinator: a tier-1 company's own report that someone else picked up stays at 50+ for 3 days after heat moves on.
