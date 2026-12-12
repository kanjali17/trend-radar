# Trend Radar

Trend Radar filters AI and tech news for developers and students. For each trend it shows **what is heating
up**, **whether it is real**, and **whether you should care**, and every claim links to its source.

**Live:** https://trend-radar-indol.vercel.app

![Trend Radar: the Radar, a trend's cited breakdown, and the daily brief](docs/demo.gif)

_Recorded from the live site by the manual `live-qa` workflow (`scripts/qa/live_qa.mjs`), which also checks every page at phone and desktop size._

The full spec is in [CLAUDE.md](CLAUDE.md). The visual reference is [docs/ui-prototype.html](docs/ui-prototype.html).

## Architecture

```
Free sources: HN (Algolia) · Reddit · GitHub search · Hugging Face · arXiv
        │  every 3 hours (.github/workflows/trends.yml)
        ▼
1. Ingest      upsert by (source, external_id), so re-runs are safe
2. Cluster     MiniLM-L6 embeddings (384d) + link keys → topics
3. Score       heat, velocity, status → snapshots
4. Explain     top topics: sources → HN comment takes → primary text → Gemini JSON → validate
        ▼
Supabase Postgres + pgvector  ◄── breakouts.yml (hourly): Hacker News + Bluesky → ratio → Gemini claim check
        ▲                     ◄── scorecard.yml (Mondays): re-measure 30-day-old topics and claims
        │ anon key, read-only RLS
Next.js 16 on Vercel (apps/web). It reads only from the DB and never calls an LLM or a paid API.
```

The default stack is **free**:
- **LLM:** Google Gemini free tier (`GEMINI_API_KEY`, OpenAI-compatible endpoint, `jobs/llm.py`) writes explainers and
  claim checks. Calls are spaced `LLM_MIN_INTERVAL` seconds apart (default 4) and retried on 429/5xx. Any other
  OpenAI-compatible provider works via `LLM_BASE_URL` / `LLM_MODEL` / `LLM_API_KEY`.
- **Takes:** top-level comments from the topic's Hacker News threads, stored as `post` sources.
- **Breakouts:** Hacker News stories and Bluesky posts (`BLUESKY_*` is optional; without it only HN runs).
- **Optional and off by default:** the paid xAI X Search (`XAI_API_KEY`) and X API v2 (`X_API_BEARER_TOKEN`)
  code paths run only when those secrets are set, and then obey the budget guard below.

Schedules (UTC): trends `15 */3 * * *`, breakouts `40 * * * *`, scorecard `30 6 * * 1`.
GitHub's cron is best-effort and skips runs under load, see "Reliable scheduling" below.

| Path | What |
|---|---|
| `jobs/fetchers/` | One fetcher per source, plus `hn_breakouts.py`, `bluesky.py` and the optional `x_breakouts.py` (official X API v2 only, no scraping) |
| `jobs/cluster.py`, `jobs/links.py` | Clustering and link keys |
| `jobs/score.py` | Heat score and breakout ratio |
| `jobs/llm.py` | Free-tier LLM client (Gemini by default) |
| `jobs/explain.py`, `jobs/claimcheck.py`, `jobs/schemas.py` | Generation, plus the validation that drops anything unsourced |
| `jobs/scorecard.py` | Weekly verdict reviews |
| `jobs/budget.py`, `jobs/xai.py` | Spend guard and xAI client (every call's cost is logged in `job_runs.cost_usd`) |
| `jobs/prompts/*.md` | All LLM prompts |
| `db/migrations/` | Schema, RLS read policies, first-verdict log, hardening (0006) |
| `apps/web/` | Radar, Trend panel/page, Breakout page, Scorecard, My concepts |

## How the numbers work

### Heat score (`jobs/score.py`)
1. Each item's engagement (HN points + comments, GitHub stars, HF likes/upvotes, Reddit score) becomes a
   **percentile within its own source**, so 300 HN points and 3,000 GitHub stars are comparable.
2. `engagement_24h` is the sum of those percentiles over the topic's items from the last 24 hours.
3. `baseline_7d` is the mean daily engagement over the previous 7 days, with a floor of 0.5.
4. `heat_raw = engagement_24h / baseline_7d × (1 + 0.25 × (source_count − 1))`. Each extra independent source adds 25%.
5. Heat decays with the age of its items, and topics built on a single paper are discounted, so a lone arXiv or
   Hugging Face paper does not outrank a topic with real multi-source traction.
6. `heat_score` is the 0–100 percentile rank of `heat_raw` across visible topics. Velocity is the change since the
   last snapshot. Status is **rising** above +5, **fading** below −5, and otherwise **peaking**.

A topic is shown only once **two different sources** carry it (this is enforced by RLS too).

### Clustering (`jobs/cluster.py`)
Items that link to the same GitHub repo, arXiv paper or HF model always merge (link keys). Other items join
the nearest topic centroid when cosine similarity is ≥ 0.70, a value tuned on live data with `tune.yml`. Leftover
items are grouped with average-linkage clustering.

### Breakout ratio (`jobs/score.py`, `jobs/run_breakouts.py`)
```
breakout_ratio = engagement_in_first_6h / max(followers × 0.01, author_median_engagement, floor)
```
Engagement is likes + reposts/quotes + replies (Bluesky), or points + comments (HN). For items older than 6 hours the
current total is scaled down linearly to a 6-hour figure. The author median comes from their other stored posts,
so it costs no extra API reads. A ratio of "41x" means 41 times what that account usually gets.
- Bluesky and X use a floor of 50. HN stories have no follower count, so the denominator is the author's median or
  a floor of 30 (a typical front-page story).
- Minimum engagement to qualify: 300 (Bluesky), 150 (HN), 1,000 likes for X (`BREAKOUT_MIN_LIKES`).
- Minimum ratio: 3 (`BREAKOUT_MIN_RATIO`). The rail keeps the top 10 per day.
- Each item gets at most one breakout row (unique index, migration 0006).

### Verdicts and the "no source, no sentence" rule
Explainers and claim checks are generated as strict JSON. Every sentence, legit-check row and take must carry
source ids from the numbered list the model was given. `jobs/schemas.py` then:
- drops any element with missing or unknown source ids (takes must cite a stored post or comment source);
- forces the verdict to **Too early** unless a surviving row cites a primary or origin source;
- removes a Try/Read action whose link isn't one of the sources;
- for breakouts, keeps only rows backed by evidence other than the post itself. With none left, the verdict is **Unverified**.

### Hype scorecard (`jobs/scorecard.py`)
Every Monday, topics and breakout claims from 27–37 days ago are re-measured with free sources: new items in the
last week, HN threads that mention them, and GitHub star growth. Each gets **stuck**, **faded** or **too early**. The first
verdict for each topic is logged from week 1 (`verdict_log`), so the job can report "verdicts held up: N of M".

**Verdict accuracy:** the first scorecard reviews land 30 days after verdict logging started (Jan 2027); the weekly scorecard job
will then report the running "verdicts held up: N of M".

**Hand-checked match rate (Dec 10, 2026):** 10 explainers (all that existed; the pipeline writes them for the top 10
topics) and 10 breakout claim checks, 113 generated claims, 39 cited sources. Every cited source opened (HTTP 200).
Of the claims a reader can see, **88 of 89 are supported or partially supported by their cited source (98.9%)**, and
74 of 89 are fully supported (83.1%); 4 more couldn't be judged from the fetched excerpt. The partial matches are
mostly small added details (a feature or benchmark name the source doesn't mention). Full results and the fixes they
led to: [docs/reviews/2026-12-10-citation-handcheck.md](docs/reviews/2026-12-10-citation-handcheck.md). Re-run with
the manual `citation-audit` workflow.

## Monthly cost

**About $0 on the default stack.** Everything runs on free tiers:

| Item | Limit that applies | Where it is enforced |
|---|---|---|
| Gemini API free tier (explainers, claim checks) | Per-minute and per-day quotas set by Google, check AI Studio for yours | calls spaced by `LLM_MIN_INTERVAL` (default 4 s); 429s retried, then the item is skipped |
| Hacker News (Firebase, Algolia), arXiv, Hugging Face | No key; public rate limits | fetchers fetch the last 24-48h only |
| Bluesky | Free account + app password (optional) | breakouts run without it |
| GitHub search | Built-in Actions token works | `GH_SEARCH_TOKEN` optional |
| Reddit | Free OAuth app (optional) | skipped without credentials |
| GitHub Actions | Free minutes for public repos; private repos have a monthly minutes quota | job `timeout-minutes` 30 / 20 / scorecard |
| Supabase, Vercel | Free plans | none needed |

**Optional paid add-ons, off unless their secret is set:** xAI X Search (about $30/mo for takes plus tokens) and the
X API (about $15-45/mo). If enabled, every paid call checks month-to-date spend in `job_runs.cost_usd` against
`MONTHLY_BUDGET_USD` (default 85) and skips when exceeded, with per-run caps `EXPLAIN_RUN_CAP_USD` = $2 and
`BREAKOUT_RUN_CAP_USD` = $1. Set spending limits in the xAI and X consoles too. Free-tier LLM calls are logged at $0.

## Reliable scheduling

GitHub's `schedule:` trigger is best-effort: runs are often delayed or dropped. So Supabase's own scheduler
(`pg_cron` + `pg_net`, free on every plan) also fires each workflow through `workflow_dispatch`:

| Job | pg_cron name | Schedule (UTC) |
|---|---|---|
| trends | `trends-dispatch` | `15 */3 * * *` |
| breakouts | `breakouts-dispatch` | `40 * * * *` |
| scorecard | `scorecard-dispatch` | `30 6 * * 1` |

Setup, once:
1. Create a fine-grained personal access token (GitHub → Settings → Developer settings → Fine-grained tokens)
   for this repository only, with **Actions: Read and write** and nothing else.
2. Save it as the Actions secret `GH_DISPATCH_TOKEN`.
3. Run the **cron-setup** workflow. It installs the schedules (`scripts/setup_cron.sql`), stores the token in
   Supabase Vault, and test-dispatches `scorecard.yml` (HTTP 204 means it works).

The GitHub `schedule:` triggers stay as a backup; each workflow's concurrency group queues a duplicate instead of
overlapping, and every job is idempotent. Check recent fires in Supabase with
`select * from cron.job_run_details order by start_time desc limit 20;` and the HTTP results in `net._http_response`.
Re-run cron-setup after rotating the token.

## Run it

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r jobs/requirements-dev.txt
python -m pytest -q jobs/tests                       # fixtures only; never calls paid APIs
python -m jobs.run_trends --dry-run --runs 2         # live free sources, in-memory store
SUPABASE_DB_URL=... python scripts/migrate.py
SUPABASE_DB_URL=... python -m jobs.run_trends        # ingest + cluster + heat
SUPABASE_DB_URL=... GEMINI_API_KEY=... python -m jobs.run_explain
SUPABASE_DB_URL=... GEMINI_API_KEY=... [BLUESKY_HANDLE=... BLUESKY_APP_PASSWORD=...] python -m jobs.run_breakouts
SUPABASE_DB_URL=... python -m jobs.run_scorecard

cd apps/web && npm install && npm run dev            # needs .env.local (see .env.example)
```

## Secrets

GitHub Actions secrets:

| Secret | Needed for |
|---|---|
| `SUPABASE_DB_URL` | All jobs. Supabase → Connect → Session pooler connection string |
| `GEMINI_API_KEY` | Explainers and claim checks. Free key from https://aistudio.google.com/apikey (skipped if unset) |
| `BLUESKY_HANDLE`, `BLUESKY_APP_PASSWORD` | Bluesky breakouts (optional, free app password) |
| `XAI_API_KEY` | Optional, paid: X Search takes; used as the LLM only if no free key is set |
| `X_API_BEARER_TOKEN` | Optional, paid: X breakout posts (skipped if unset) |
| `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`, `REDDIT_USER_AGENT` | Reddit OAuth (optional) |
| `GH_SEARCH_TOKEN` | Optional PAT; the built-in Actions token works |

Vercel environment variables: `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY` (the publishable key).
