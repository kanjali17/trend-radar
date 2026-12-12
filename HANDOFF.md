# Handoff

Written Dec 12, 2026 for Harsha (GitHub `Harsha0912`), who is joining as a collaborator. It is a map of the whole project: what it is, how it works, where things stand and who controls what. It holds no secret values. Ask anjali (`kanjali17`) for access to anything listed under "Accounts".

Read these next, in this order:
1. [CLAUDE.md](CLAUDE.md): the original spec. Some of it has been overridden since; DECISIONS.md says where.
2. [DECISIONS.md](DECISIONS.md): every choice someone might ask "why?" about, dated, newest at the bottom.
3. [CONTRIBUTING.md](CONTRIBUTING.md): how work is split, reviewed and merged.
4. [docs/importance.md](docs/importance.md): how the Radar decides what matters.

## What it is

Since filters AI and tech news for developers and students. For every story it answers three questions: what is it, is it real, and should I care. Every generated sentence links to a stored source.

**Live:** https://trend-radar-indol.vercel.app

Pages in the web app (`apps/web/app/`):

| Route | What it shows |
|---|---|
| `/` | The Radar: stories ranked by importance, must-knows first, with category chips, For you, search, follow, and the breakout rail |
| `/signal` | The Signal: what credible builders think of today's top trends (mood bar, kept posts, "why we kept this"), plus "From the labs", official posts from big companies |
| `/t/[slug]` | A trend: What is it, Explain like I'm new, glossary, Should I care, Is it real, What builders think, Sources. Opens as a side panel over the Radar, or as a full page on a direct visit |
| `/b/[id]` | A breakout post: why it is breaking out, claim check, sources |
| `/concepts` | Glossary terms the reader has opened (localStorage) |
| `/feed.xml` | RSS of the top trends, `?category=` filters |

There are no accounts. Follows, interests, picked companies, concepts and "since your last visit" live in the browser's localStorage.

## Architecture

```
Free sources, every 3 hours (.github/workflows/trends.yml)
  HN (Algolia) · company newsrooms and blogs (RSS, sitemaps) · tech press and Techmeme (RSS)
  · GitHub search · Hugging Face · arXiv · Reddit (off until OAuth secrets exist)
        │
        ▼
 jobs/run_trends.py   ingest → cluster (MiniLM embeddings + link keys) → heat → importance → snapshots
 jobs/run_explain.py  top topics: sources → primary text → Gemini strict JSON → drop anything uncited
        │
        ▼
 Supabase Postgres + pgvector ◄── signal.yml (daily 11:35 UTC): X posts + HN comments → voice filter → stance
                              ◄── breakouts.yml (hourly :40): HN (+ X once a day) → breakout ratio → claim check
                              ◄── scorecard.yml (Mondays): re-measure 30-day-old verdicts (no page yet)
        │  anon key, read-only RLS
        ▼
 Next.js 16 on Vercel Hobby (apps/web). Reads the DB only. Never calls an LLM or a paid API.
```

| Layer | Choice |
|---|---|
| Web | Next.js 16 (App Router, Cache Components), TypeScript, Tailwind, deployed on Vercel Hobby |
| Jobs | Python 3.12 scripts run by GitHub Actions |
| Scheduling | Supabase `pg_cron` + `pg_net` call each workflow's `workflow_dispatch`, because GitHub's own cron dropped most runs. GitHub schedules stay as a backup. Setup: the `cron-setup` workflow and `scripts/setup_cron.sql` (see README, "Reliable scheduling") |
| Database | Supabase Postgres + pgvector. Migrations in `db/migrations/`, applied with `scripts/migrate.py` |
| Embeddings | all-MiniLM-L6-v2 through fastembed (ONNX, no torch), 384 dims |
| LLM | Gemini free tier through its OpenAI-compatible endpoint (`jobs/llm.py`). Any OpenAI-compatible provider works via `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` |

The jobs connect with a Postgres connection string (`SUPABASE_DB_URL`), so each step commits in one transaction. Every job is idempotent: items upsert on `(source, external_id)`, and a re-run creates no duplicates.

### Key files

| Path | Job |
|---|---|
| `jobs/fetchers/` | One fetcher per source (`hn.py`, `rss.py`, `github.py`, `hf.py`, `arxiv.py`, `reddit.py`, `x_search.py`, `x_breakouts.py`, `hn_breakouts.py`, `hn_voices.py`, `bluesky.py`) |
| `jobs/config.py` | Feed lists: `RSS_FEEDS` (company blogs), `NEWS_FEEDS` (press and aggregators), `SITEMAP_FEEDS` (Anthropic and xAI have no feed) |
| `jobs/cluster.py`, `jobs/links.py` | Clustering (cosine ≥ 0.70) and link keys (same repo, paper, model or article URL always merge) |
| `jobs/score.py` | Heat, `source_family`, breakout ratio |
| `jobs/importance.py`, `jobs/actors.py` | Importance score and the list of tier-1 and tier-2 companies |
| `jobs/rank.py`, `jobs/pipeline.py`, `jobs/store.py` | Ranking, the trends pipeline, and batched Postgres writes |
| `jobs/explain.py`, `jobs/claimcheck.py`, `jobs/schemas.py` | Generation and the validation that drops anything without a source |
| `jobs/voices.py`, `jobs/voices_allowlist.py`, `jobs/sentiment.py`, `jobs/labs.py` | The Signal: credibility rules, stance labels, official company accounts |
| `jobs/budget.py`, `jobs/xai.py` | Spend guard for paid calls; every call's cost goes to `job_runs.cost_usd` |
| `jobs/prompts/*.md` | Every LLM prompt |
| `apps/web/lib/citations.ts` | The one citation rule every page uses (`presentExplainer`, `presentClaimCheck`) |
| `apps/web/lib/radar.ts`, `signal.ts`, `labs.ts`, `visits.ts`, `local.ts` | Radar order, Signal, company picks, "since your last visit", localStorage keys |

## Data sources

| Source | How | Cost |
|---|---|---|
| Hacker News | Algolia search API, plus top-level comments as "takes" and as Signal voices | Free |
| Company newsrooms and blogs | RSS: OpenAI, Google DeepMind, Google AI, Google, Hugging Face, Mistral, Meta, Microsoft, Apple (newsroom and ML research), NVIDIA (blog and developer blog), AWS (ML blog, news, What's New), Mozilla, GitHub (blog and changelog), Google Developers, Cloudflare. Sitemaps for Anthropic and xAI | Free |
| Tech press and aggregators | RSS: TechCrunch, The Verge, Ars Technica, The Register, Wired, CNBC Tech, Bloomberg Technology, 404 Media, Techmeme, Lobsters. Stored as source `news`, each outlet its own source, never used as evidence for a verdict. A Techmeme entry counts as the outlet it links | Free |
| GitHub, Hugging Face, arXiv | Search API, Hub API and daily papers, arXiv API. An arXiv paper and its HF listing count as one source | Free |
| X API v2 | Official API only, never scraping. Creator feeds: one `from:` search over about 50 big tech creators and reporters three times a day, stored as Radar items (jobs/creators.py). The daily Signal job (6 trends × 25 posts, author lookups cached 30 days), one daily `from:` search of official company accounts for "From the labs", and one X breakout search a day (repo variables `X_BREAKOUTS`, `X_BREAKOUT_HOURS`). Estimate about $42/month | Paid, capped at $50/month in the X Developer Console. In code, `MONTHLY_BUDGET_USD` (defaults to 85 in the workflows unless the repo variable sets it lower) and per-run caps such as `SIGNAL_RUN_CAP_USD` stop paid calls, so the console cap is the tighter limit |
| Gemini | Free tier. Names topics, writes explainers and claim checks, labels stance. Calls spaced `LLM_MIN_INTERVAL` seconds (default 4); a Gemini outage skips work but does not fail the run | Free |
| Reddit, Bluesky | Code exists; off until their secrets are added | Free |
| xAI X Search | Code exists, off unless `XAI_API_KEY` is set | Paid, off |

The paid-spend guard was model-checked: `formal/Budget.tla` shows the cap can be passed by at most one call per running job. See `formal/README.md`.

## Ranking: importance replaced heat

**Heat** (`jobs/score.py`) measures how much louder a topic is in the last 24 hours than its own 7-day baseline, with a bonus per extra source and age decay. It measures reaction. It could not tell a loud joke app from a quiet launch that changes your work, and it did not know who was speaking.

**Importance** (`jobs/importance.py`) asks whether a builder would be worse off not knowing this. It combines six parts:

| Part | Weight |
|---|---|
| Discussion: credible voices kept by the filter, or HN comment volume | 0.35 |
| Actor: a tier-1 company's own announcement scores highest; a story about one scores less | 0.15 |
| Event type: launch, security, product change, policy, drama, research, funding, evergreen | 0.15 |
| Attention: today's heat / 100 | 0.15 |
| Corroboration: independent source families | 0.10 |
| Substance: a primary source exists (company post, paper, repo, model) | 0.10 |

Freshness decays by event type (24h for drama, up to 96h for policy and security). A tier-1 company's confirmed launch or security event is a **must-know** (80+) and sits at the top. The full rules and floors are in [docs/importance.md](docs/importance.md); the research behind it is in the project files (`importance-ranking.md`).

Why it replaced heat: on a hand-picked golden set of stories a builder should not miss (Dec 8 to 12), importance put 15 of 16 visible golden stories in the top 10, and heat put 9 of 16. Heat still exists as one input and drives sparklines and velocity, but the heat UI was removed from the Radar.

## What was cut in the sweep (Dec 12)

anjali asked for a sweep from the point of view of someone into tech who wants to learn. Removed: the Scorecard page, the Brief page, the trend page's "Key takes" and "Who's talking" bar, the onboarding tour, and the Timeline when it has a single event. The first-run interest picker (`components/Onboarding.tsx`) stays. Kept: Radar, Signal, trend pages, the breakout rail and page, My concepts, follow, search, interests and the RSS feed. The weekly scorecard job still logs verdicts, so the page can come back once 30 days of history exist (from about mid-January 2027). This overrides the spec's Phase 5 scorecard and the brief.

Note: README.md still describes some of the old state (heat as the ranking, Bluesky breakouts, the Brief and Scorecard pages). Trust this file and DECISIONS.md where they differ.

## Tests

| Kind | Where | What |
|---|---|---|
| Unit and integration | `jobs/tests/` | Fixtures only (saved API responses). Never hits paid APIs. Postgres tests run when `TEST_DATABASE_URL` is set; CI provides pgvector |
| Property tests from past bugs | `jobs/tests/props/` (Hypothesis), `apps/web/lib/*.props.test.mjs` (fast-check) | One test per fixed bug, each failing on the pre-fix code. About 118 tests for 110 bugs; catalogue in `docs/reviews/2026-12-12-bug-properties.md`. **Rule: every bug fix adds a property test that fails before the fix** |
| Invariants | `jobs/tests/test_invariants_*.py`, `apps/web/lib/invariants.test.mjs`, Z3 proofs, `formal/Budget.tla` | Rules the system relies on (one repo is one topic, spend cap holds, importance never rises with no new activity, ranks have no gaps). Table in [docs/invariants.md](docs/invariants.md) |
| Golden-set eval | `jobs/eval_golden.py`, run in CI by `jobs/tests/test_importance_eval.py` | Hand-picked must-know stories per stored day (`jobs/tests/fixtures/golden_days.json`) against the ranking. Add each new stored day as a held-out check |
| Web unit tests | `apps/web/lib/*.test.mjs` | `npm test` (node's test runner) |
| Live QA | `live-qa` workflow, `scripts/qa/live_qa.mjs` | Checks every page on the live site at phone and desktop size; also records the README GIF |
| Citation audit | `citation-audit` workflow, `scripts/audit_citations.py` | Opens every cited source. Last hand-check: 98.9% of visible claims supported or partly supported |

Other manual workflows: `tune` (clustering threshold sweep), `importance-backtest` (heat vs importance on stored days).

## Run it locally

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r jobs/requirements-dev.txt
python -m pytest -q jobs/tests                        # fixtures only
python -m jobs.run_trends --dry-run --runs 2          # live free sources, in-memory store, no DB needed

# Against a database (your own Supabase project, or one anjali shares):
SUPABASE_DB_URL=... python scripts/migrate.py
SUPABASE_DB_URL=... python -m jobs.run_trends
SUPABASE_DB_URL=... GEMINI_API_KEY=... python -m jobs.run_explain

cd apps/web && npm ci
cp ../../.env.example .env.local                      # fill in the two NEXT_PUBLIC_ values
npm run dev
npm run lint && npx next typegen && npx tsc --noEmit && npm test && npm run build   # what CI runs
```

Never set `X_API_BEARER_TOKEN` or `XAI_API_KEY` locally unless you mean to spend money.

## Environment variables and secrets (names only)

GitHub Actions secrets:

| Name | For | Status (Dec 12) |
|---|---|---|
| `SUPABASE_DB_URL` | All jobs (Supabase session pooler string) | Set |
| `GEMINI_API_KEY` | Naming, explainers, claim checks, stance | Set |
| `X_API_BEARER_TOKEN` | Signal, From the labs, X breakouts (paid) | Set |
| `GH_DISPATCH_TOKEN` | Fine-grained PAT (Actions read/write, this repo) that pg_cron uses to dispatch workflows | Set |
| `GH_SEARCH_TOKEN` | Optional PAT for GitHub search; the built-in token works | Optional |
| `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`, `REDDIT_USER_AGENT` | Reddit OAuth | Not set |
| `BLUESKY_HANDLE`, `BLUESKY_APP_PASSWORD` | Bluesky breakouts | Not set |
| `XAI_API_KEY` | xAI X Search (paid) | Not set, keep off |

GitHub Actions variables: `MONTHLY_BUDGET_USD`, `SIGNAL_TOPICS`, `SIGNAL_X_POSTS`, `X_BREAKOUTS`, `X_BREAKOUT_HOURS`.

Vercel environment variables: `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` (the publishable key).

Optional job settings: `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_MIN_INTERVAL` (swap the LLM provider or pace calls). `.env.example` also lists `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` from the spec; the jobs use `SUPABASE_DB_URL` instead. `.env.example` is not complete: it misses `GH_DISPATCH_TOKEN`, the `LLM_*` settings and the Actions variables above. Never commit a real value; `.env*` is gitignored.

## Team rules

The full rules are in [CONTRIBUTING.md](CONTRIBUTING.md). The short version:

- One branch and one small PR per idea. Never commit to `main`.
- **Claim first** in [issue #4, Agent coordination](https://github.com/kanjali17/trend-radar/issues/4): name the files you will touch, and read the latest claims so two people or agents never edit the same files. Post "Done" when the PR is up or merged.
- Someone other than the author reviews. The author merges once CI is green and review and QA pass. Agents merge their own PRs without asking.
- Fill in the PR template (What, Why, How to test, checklist).
- Add a dated entry to [DECISIONS.md](DECISIONS.md) for any choice someone might ask "why?" about. Write review findings to `docs/reviews/<date>-<topic>.md`.
- Hard rules: no source, no sentence; a topic shows only once two independent sources carry it; no scraping X; no paid service without anjali's OK; tests and CI never call paid APIs.
- Commit style: an instruction in plain words ("Add", "Fix"), no prefixes, no emoji. Docs: sentence-case headings, active voice, no em dashes.

Most work so far was done by Claude agents in parallel threads, each claiming files in #4. Expect to see their claims and PRs there.

## Current state (Dec 12, 2026)

- Phases 1 to 6 of the spec are done and live, with the changes above (importance ranking, the Signal, the sweep).
- The trends job runs every 3 hours and breakouts hourly; recent runs are green.
- The latest merged work (PR #45) added more press and newsroom feeds and made each news outlet its own source, so a story covered by two outlets becomes visible without an HN thread.

## Open work

1. **Single-source stories are still hidden.** The two-source rule hides big stories that only one source carries (in the golden set, 22 of 38 must-know stories never became visible, for example HN-only threads). PR #45 helps by counting each outlet separately. Next ideas: more independent editor feeds, or a rule that lets a tier-1 company's own announcement show on one source. Changing the rule changes a hard rule of the spec, so check with anjali first.
2. **Per-person feed sorting by picked companies.** Readers can pick companies, but today the picks only filter the "From the labs" lane on `/signal` (`apps/web/lib/labs.ts`, `LabsLane.tsx`, key `tr.companies`). The Radar and Signal order does not use them yet. The plan in `importance-ranking.md`: keep the top 3 must-knows the same for everyone, then order the rest by `importance × (1 + 0.5 × match)`, capped at ×1.5, in the browser.
3. **Vercel daily deploy limit.** The project is on Vercel Hobby, which caps deployments per day. On busy days Vercel answers "Deployment rate limited, retry in 24 hours", so merged web changes may not reach production until the next day. Batch web PRs, or ask anjali about upgrading.
4. From [docs/ROADMAP.md](docs/ROADMAP.md): 24px tap areas for citation chips and a bottom sheet for citations on phones; re-run the citation audit after explainers regenerate; paper link-key merges; skip claim checks for opinion essays; add Reddit and Bluesky secrets.
5. The scorecard page returns once 30 days of verdicts exist (mid-January 2027).
6. README.md needs updating to match the current state (see the note under the sweep).

## Accounts only anjali controls

You cannot do these yourself. Ask anjali.

| Account | What it holds |
|---|---|
| GitHub repo `kanjali17/trend-radar` (owner) | Actions secrets and variables, workflow settings, branch protection, collaborator access |
| Supabase project `trend-radar` (org "Trend Radar") | The production database, `pg_cron` schedules, Vault (stores the dispatch token), connection strings and keys |
| Vercel project (Hobby) | Production deploys, environment variables, the `trend-radar-indol.vercel.app` domain, the plan and its deploy limit |
| X Developer Console | `X_API_BEARER_TOKEN`, billing, the $50/month spend cap |
| Google AI Studio | `GEMINI_API_KEY` and its free-tier quota |
| GitHub fine-grained PAT | `GH_DISPATCH_TOKEN` (after rotating it, re-run the `cron-setup` workflow) |
| Not created yet | Reddit OAuth app, Bluesky app password, xAI console (only if a paid xAI feature is approved) |

If you need a database to work against, the simplest path is your own free Supabase project: run `scripts/migrate.py` against it and `python -m jobs.run_trends` to fill it, then point `apps/web/.env.local` at it.
