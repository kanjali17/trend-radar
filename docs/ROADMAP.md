# Roadmap and goals

Read this before you pick up work on Trend Radar, whether you are a person or an agent. CLAUDE.md is the full spec, DECISIONS.md explains why things are the way they are, and docs/reviews has review snapshots.

## The goal

Trend Radar filters AI and tech news for developers and students. For every trend it answers three questions: what is it, is it real, and should I care. Every claim links to its source.

## Rules every change is checked against

1. **No source, no sentence.** Every generated sentence, legit-check row and take cites a stored source. Anything without one is not shown. No verdict without primary evidence; otherwise "Too early".
2. **Two sources before a topic shows.** Topics that only one source carries stay hidden. Exception (Dec 13): a tier-1 AI lab's own launch, security or policy post shows right away, labelled as an official post.
3. **No scraping X, and no surprise costs.** X data only through the official APIs. Paid services need the owner's OK, and tests and CI never call them.
4. **Smooth for a first-time student.** A new visitor understands the Radar in about 10 seconds, and every flow works on a phone.

## Phases (Dec 10, 2026)

| Phase | Status |
| --- | --- |
| 1: data pipeline | Done. Reddit is blocked until OAuth secrets are added. Lab blog RSS feeds (OpenAI, Google DeepMind, Google AI, Hugging Face) are the origin source. |
| 2: Radar UI | Done and live. |
| 3: trend pages with sources | Done. Explainers depend on Gemini's free tier being up. |
| 4: breakout posts | Done, from HN only until Bluesky secrets are added. |
| 5: usefulness | Interests, For you, concepts, scorecard placeholder, search and follow are done. Mobile pass done. Return loop shipped: since-last-visit strip, follow badges, Top/Rising, onboarding, daily brief, RSS. |
| 6: launch | Done. README with demo GIF, hand-checked match rate (98.9% of visible claims supported or partly supported), and a phone + desktop pass of every page on the live site (no overflow, no console errors). |

## What is next, roughly in order

1. Phone polish: citation chips are about 20px tall; give them a 24px tap area, and open citations in a bottom sheet as the spec asks.
2. Done Dec 13: citation audit re-run and hand-checked (98.6% of 141 judgeable claims). Follow-ups are in docs/reviews/2026-12-13-citation-handcheck.md.
3. Clustering: a paper's "origin" source was once a different paper (WeMM / OmniDeBERTa). Look at link-key merges for papers.
4. Breakouts: skip claim checks for opinion essays, and look for the obvious primary source (bill PDF, vendor advisory) before calling a claim unverified.
5. Add Reddit OAuth and Bluesky secrets (needs the owner).
6. Research P2 ideas: weekly goal ring, mute topics.
