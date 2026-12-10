# Review loop, round 1 (Dec 10, 2026)

This is a snapshot from Dec 10, 2026, so check the code before you trust any line in it.

## How it ran

Five reviewers worked in parallel: backend, frontend, spec audit, QA/UX and code quality. Four engineers then fixed in separate worktrees, and a judge who wrote none of the code reviewed the merged diff. QA checked the Vercel preview in a real browser. The Build thread fixed the UI findings in its own files.

## Fixed

- Topics that went quiet kept heat 100 and "rising" forever (PR 1).
- A returning story made a duplicate topic (PR 1).
- A verdict could stand on an HN thread alone (PR 1).
- The Radar badge and action could disagree with the Trend page (PR 1).
- A database outage was cached as "Not on the radar" (PR 1).
- Rows of hidden topics and `job_runs.error` tracebacks were readable with the anon key (PR 1).
- The same breakout could be inserted twice across UTC midnight (PR 1).
- Explainer action links failed on small URL differences, and setup and reading times got swapped (PR 1).
- GitHub cron dropped most runs, so pg_cron now dispatches them (PR 2).
- A Gemini outage stalled the explainer job for 20 minutes and turned it red (PR 3).
- UI: modal 404 wiped the app, overlay focus, mobile verdict badges, cumulative "per hour" bars and more (Build thread, on main).

## Still open

- Some generated text has no citation: "Matters to", glossary definitions, action reasons and breakout claim summaries. These need `source_ids` in the schema and prompts.
- Mobile citations should open a bottom sheet (done by the Build thread; verify live).
- Phase 6 quality check: 20 explainers and 10 claim checks by hand.
- Code quality items: the free LLM client still imports types from `xai.py`, and the citation remap exists twice (`explain.py` and `claimcheck.py`).
