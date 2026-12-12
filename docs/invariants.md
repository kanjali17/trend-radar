# Invariants

The rules Trend Radar relies on without saying so, how each one was checked, and what was found.
"Proved" means a solver or model checker covered every case within the stated model. "Checked" means
a property test ran hundreds or thousands of generated cases against the real code. Where a formula is
proved in Z3, a refinement test checks that `jobs/score.py` computes exactly that formula. Flipping the
gravity sign, changing the family bonus, dropping the author median, negating followers or changing the
6h scaling each fail a test (mutation-checked). Each check lives
in the repo, so CI keeps it true.

How to rerun: `python -m pytest -q jobs/tests` (Hypothesis and Z3 checks), `cd apps/web && npm test`
(seeded web properties), and TLC for `formal/Budget.tla` (see [formal/README.md](../formal/README.md)).

## Found and fixed

| # | Invariant | Method | Result | Fix |
|---|---|---|---|---|
| K2 | Items that share a link key (same repo, paper or model) land in the same topic | Hypothesis, 400 scenes (`test_invariants_cluster.py`) | **Counterexample.** Item A joined topic T by embedding; item B, the same repo, started a new topic, so one repo became two trends | #29: key-sharing items are placed as one group |
| B2 | Paid spend never passes the monthly cap by more than one call per running job | TLA+ / TLC (`formal/Budget.tla`) + Hypothesis + Postgres test | **Counterexample.** Concurrent jobs each read spend once at start (billed 18 against a limit of 10), and a run killed by its timeout never wrote its spend, so the overspend was unbounded | #33: per-call ledger in `job_runs`, with spend re-read before each call. TLC checks 11.4M states clean; the bound includes one in-flight call per killed run |
| B3 | `job_runs` matches what the providers billed | TLC `LedgerHonest` | **Counterexample** (same killed run) | #33 |
| B4 | A failed spend read doesn't let a run use stale numbers | Review + unit test | **Counterexample.** The fallback was the start-of-run snapshot | #33: uses the last successful read |
| V3 | "Since your last visit" calls a topic new only if it wasn't there before | Seeded property (`invariants.test.mjs`) | **Counterexample.** With 260 topics the snapshot kept 200, so 60 old topics showed as new | #38: 1,000 cap plus a `truncated` flag |
| I3 | With no new activity, importance never rises as time passes | Hypothesis, 3,000 cases (`test_invariants_importance.py`) | **Counterexample.** 26.7 at 35.9h and 41.0 at 36.1h, because the 36h window was anchored to now | #41: window anchored to the newest activity, future dates clamped to now |

## Holds

| # | Invariant | Method | Result |
|---|---|---|---|
| K1 | Every new item is placed exactly once (an existing topic or one new group) | Hypothesis, 400 scenes | Holds |
| K3 | An item whose key an existing topic already has joins an existing topic | Hypothesis, 400 scenes | Holds |
| S1 | Normalized engagement is in (0, 1] and never lower for more engagement within a source | Hypothesis | Holds |
| S2 | Heat is in [0, 100], 0 for no activity, order-preserving, and the top active topic gets 100 | Hypothesis | Holds |
| S3 | heat_raw >= 0; it rises with 24h engagement and source families, falls with baseline and age | **Z3 proof** over all reals (decay is any positive non-decreasing function), a refinement test that the code is that formula (all six source kinds incl. HF), and Hypothesis on the code for age and a new family | Proved |
| S4 | The status shown always matches the rounded velocity shown (rising > 5, fading < -5, else peaking) | Hypothesis on the code | Holds |
| S5 | Breakout ratio: denominator >= floor > 0, ratio >= 0, up with engagement, down with audience or usual median, at most engagement / floor | **Z3 proof** + refinement + Hypothesis monotonicity on the code | Proved |
| S6 | The first-6h estimate is <= the total, grows with the total, and has no jump at 6h | **Z3 proof** (bound, monotone) + refinement + Hypothesis continuity check on the code | Proved |
| I1 | Importance is in [0, 100]; a must-know is >= 75 | Hypothesis, 500 topics | Holds |
| I2 | More heat never lowers importance | Hypothesis, 500 topics | Holds |
| B1 | `can_spend` never approves a call that would start past the cap | Hypothesis | Holds |
| X1 | The paid X breakout search runs at most once per listed hour per UTC day, across duplicate dispatches, and does run in every slot that has a run | Hypothesis, 500 schedules over 3 days (safety and liveness) | Holds, with two exceptions. A search that returns 0 posts doesn't advance the clock, so it can repeat, but it reads 0 posts and costs $0. A run killed between the X response and `upsert_items` (a few lines later) is billed but stores nothing, so the next run in that slot pays again; its spend is in the ledger (B2), so the cap still holds |
| D1 | At most one breakout per post | `unique index breakouts_item_id_key` (migration 0006) + the insert path catches the conflict | Enforced by the database |
| D2 | At most 10 new breakouts per UTC day | Code reading: `len(today) + created >= PER_DAY` before each insert, and runs are serialized by the `breakouts` concurrency group (`cancel-in-progress: false`) | Holds while runs are serialized |
| J1 | Re-running the trends job creates no duplicate items, topics or memberships | Postgres test `test_rerun_creates_no_duplicates`; upserts on `(source, external_id)`, `on conflict do nothing`, one transaction per apply | Holds |
| J2 | Slugs are unique, and a visible topic's slug never changes | Code reading: `slugify` loops until free; renames only while not visible; `source_count` only grows | Holds |
| R1-R3 | Ranks are 1..N with no gaps, must-knows first, then by score, unscored and cold topics dropped, NEW iff first seen < 24h ago | Seeded property, 1,000 radars | Holds |
| V1-V2 | The baseline is fixed for a whole visit, and a new visit compares with the last view | Seeded property, 1,000 visit sequences | Holds |
| F1 | A followed topic is badged iff heat moved > 15 or its verdict changed | Seeded property | Holds |
| C1-C4 | Everything shown cites numbered sources; a verdict needs a cited row, an action a sourced summary, Try/Read an http link, Skip a cited reason; `normalizeExplainer` is idempotent | Seeded property, 5,000 explainers, every guarded branch reached | Holds |
| C5 | A claim verdict other than unverified needs a cited row | Seeded property | Holds |

## By design, not invariants

- **Adding an older item can lower a topic's heat.** Heat decays with the topic's age, and an older item shows the topic is older. This is HN-style gravity, not a bug.
- **Items outside the 8-day heat window still count toward the multi-source bonus** when the pipeline passes them. The pipeline loads only the 8-day window, so this never happens in practice.
- **The Python and TS citation cleaners differ on exotic whitespace and Unicode digits** (`\x1c`, `﻿`, `[١]`). The TS side is never looser than the Python side on what it shows, so nothing uncited gets through.
