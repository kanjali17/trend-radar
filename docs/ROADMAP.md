# Roadmap and goals

Read this before you pick up work on Trend Radar, whether you are a person or an agent. CLAUDE.md is the full spec, DECISIONS.md explains why things are the way they are, and docs/reviews has review snapshots.

## The goal

Trend Radar filters AI and tech news for developers and students. For every trend it answers three questions: what is it, is it real, and should I care. Every claim links to its source.

## Rules every change is checked against

1. **No source, no sentence.** Every generated sentence, legit-check row and take cites a stored source. Anything without one is not shown. No verdict without primary evidence; otherwise "Too early".
2. **Two sources before a topic shows.** Topics that only one source carries stay hidden.
3. **No scraping X, and no surprise costs.** X data only through the official APIs. Paid services need the owner's OK, and tests and CI never call them.
4. **Smooth for a first-time student.** A new visitor understands the Radar in about 10 seconds, and every flow works on a phone.

## Phases (Dec 10, 2026)

| Phase | Status |
| --- | --- |
| 1: data pipeline | Done. Reddit is blocked until OAuth secrets are added; there is no RSS fetcher yet. |
| 2: Radar UI | Done and live. |
| 3: trend pages with sources | Done. Explainers depend on Gemini's free tier being up. |
| 4: breakout posts | Done, from HN only until Bluesky secrets are added. |
| 5: usefulness | Interests, For you, concepts, scorecard placeholder, search and follow are done. Mobile pass done. |
| 6: launch | README rewritten. Demo GIF and the hand-checked match rate are still to do. |

## What is next, roughly in order

1. Confirm LLM names and explainers come through on the live site, then run QA again.
2. The return loop from the stickiness research: a "since your last visit" strip, a daily brief, an RSS feed, follow change badges, a Rising vs Top toggle, and first-run onboarding.
3. Phase 6: record the demo GIF, hand-check 20 explainers and 10 claim checks, and publish the match rate.
4. Add Reddit OAuth and Bluesky secrets (needs the owner).
