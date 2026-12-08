# Trend Radar

Trend Radar filters AI and tech news for developers and students. For each trend it shows **what is heating
up**, **whether it is real**, and **whether you should care**, and every claim links to its source.

**Live:** https://trend-radar-indol.vercel.app

<!-- Demo GIF: record the Radar → Trend panel → Breakout page flow and save it as docs/demo.gif -->

The full spec is in [CLAUDE.md](CLAUDE.md). The visual reference is [docs/ui-prototype.html](docs/ui-prototype.html).

## Architecture

```
Free sources: HN (Algolia) · Reddit · GitHub search · Hugging Face · arXiv
        │  every 3 hours (.github/workflows/trends.yml)
        ▼
1. Ingest      upsert by (source, external_id), so re-runs are safe
2. Cluster     MiniLM-L6 embeddings (384d) + link keys → topics
3. Score       heat, velocity, status → snapshots
4. Explain     top 10 topics: sources → xAI X Search takes → primary text → grok-4.3 JSON → validate
        ▼
Supabase Postgres + pgvector  ◄── breakouts.yml (every 6h): X API search → ratio → claim check
        ▲                     ◄── scorecard.yml (weekly): re-measure 30-day-old topics and claims
        │ anon key, read-only RLS
Next.js 16 on Vercel (apps/web). It reads only from the DB and never calls a paid API.
```

| Path | What |
|---|---|
| `jobs/fetchers/` | One fetcher per source, plus `x_breakouts.py` (official X API v2 only, no scraping) |
| `jobs/cluster.py`, `jobs/links.py` | Clustering and link keys |
| `jobs/score.py` | Heat score and breakout ratio |
| `jobs/explain.py`, `jobs/claimcheck.py`, `jobs/schemas.py` | Generation, plus the validation that drops anything unsourced |
| `jobs/scorecard.py` | Weekly verdict reviews |
| `jobs/budget.py`, `jobs/xai.py` | Spend guard and xAI client (every call's cost is logged in `job_runs.cost_usd`) |
| `jobs/prompts/*.md` | All LLM prompts |
| `db/migrations/` | Schema, RLS read policies, first-verdict log |
| `apps/web/` | Radar, Trend panel/page, Breakout page, Scorecard, My concepts |

## How the numbers work

### Heat score (`jobs/score.py`)
1. Each item's engagement (HN points + comments, GitHub stars, HF likes/upvotes, Reddit score) becomes a
   **percentile within its own source**, so 300 HN points and 3,000 GitHub stars are comparable.
2. `engagement_24h` is the sum of those percentiles over the topic's items from the last 24 hours.
3. `baseline_7d` is the mean daily engagement over the previous 7 days, with a floor of 0.5.
4. `heat_raw = engagement_24h / baseline_7d × (1 + 0.25 × (source_count − 1))`. Each extra independent source adds 25%.
5. `heat_score` is the 0–100 percentile rank of `heat_raw` across visible topics. Velocity is the change since the
   last snapshot. Status is **rising** above +5, **fading** below −5, and otherwise **peaking**.

A topic is shown only once **two different sources** carry it (this is enforced by RLS too).

### Clustering (`jobs/cluster.py`)
Items that link to the same GitHub repo, arXiv paper or HF model always merge (link keys). Other items join
the nearest topic centroid when cosine similarity is ≥ 0.70, a value tuned on live data with `tune.yml`. Leftover
items are grouped with average-linkage clustering.

### Breakout ratio (`jobs/score.py`)
```
breakout_ratio = engagement_in_first_6h / max(followers × 0.01, author_median_engagement, 50)
```
Engagement is likes + reposts/quotes + replies. For posts older than 6 hours, the current total is scaled down
linearly to a 6-hour figure. The author median comes from their other posts we've stored, which costs no extra
API reads. A ratio of "41x" means 41 times what that account usually gets. The rail keeps the top 10 per day with at
least 1,000 likes.

### Verdicts and the "no source, no sentence" rule
Explainers and claim checks are generated as strict JSON. Every sentence, legit-check row and take must carry
source ids from the numbered list the model was given. `jobs/schemas.py` then:
- drops any element with missing or unknown source ids (takes must cite an X post that xAI's own citations returned);
- forces the verdict to **Too early** unless a surviving row cites a primary or origin source;
- removes a Try/Read action whose link isn't one of the sources;
- for breakouts, keeps only rows backed by evidence other than the post itself. With none left, the verdict is **Unverified**.

### Hype scorecard (`jobs/scorecard.py`)
Every Monday, topics and breakout claims from 27–37 days ago are re-measured with free sources: new items in the
last week, HN threads that mention them, and GitHub star growth. Each gets **stuck**, **faded** or **too early**. The first
verdict for each topic is logged from week 1 (`verdict_log`), so the page can report "verdicts held up: N of M".

**Verdict accuracy:** the first reviews land 30 days after verdict logging started. This section will report the
running N of M from `/scorecard`, plus the hand-checked match rate from the launch quality check (20 explainers and
10 claim checks compared against their sources).

## Monthly cost

| Item | Estimate |
|---|---|
| xAI X Search for takes (top 10 topics, ~12 posts, at most once per 12h per topic) | ~$30 |
| X API breakout search (4 runs/day × 25 posts + authors) | ~$15 for posts, up to ~$30 for profiles |
| grok-4.3 tokens (explainers + claim checks) | ~$12 |
| Supabase, Vercel, GitHub Actions, HN, GitHub, HF, arXiv | free tiers |
| **Target** | **≈ $85 (lean ≈ $50)** |

Guardrails: every paid call checks month-to-date spend from `job_runs` against `MONTHLY_BUDGET_USD` (default 85)
and skips if it's exceeded. Each run also has a cap: `EXPLAIN_RUN_CAP_USD` = $2 and `BREAKOUT_RUN_CAP_USD` = $1. Set
spending limits in the xAI console and the X Developer Console as well.

## Run it

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r jobs/requirements-dev.txt
python -m pytest -q jobs/tests                       # fixtures only; never calls paid APIs
python -m jobs.run_trends --dry-run --runs 2         # live free sources, in-memory store
SUPABASE_DB_URL=... python scripts/migrate.py
SUPABASE_DB_URL=... python -m jobs.run_trends        # ingest + cluster + heat
SUPABASE_DB_URL=... XAI_API_KEY=... python -m jobs.run_explain
SUPABASE_DB_URL=... X_API_BEARER_TOKEN=... XAI_API_KEY=... python -m jobs.run_breakouts
SUPABASE_DB_URL=... python -m jobs.run_scorecard

cd apps/web && npm install && npm run dev            # needs .env.local (see .env.example)
```

## Secrets

GitHub Actions secrets:

| Secret | Needed for |
|---|---|
| `SUPABASE_DB_URL` | All jobs. Supabase → Connect → Session pooler connection string |
| `XAI_API_KEY` | Explainers, X takes, claim checks (skipped if unset) |
| `X_API_BEARER_TOKEN` | Breakout posts (skipped if unset) |
| `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`, `REDDIT_USER_AGENT` | Reddit OAuth (optional) |
| `GH_SEARCH_TOKEN` | Optional PAT; the built-in Actions token works |

Vercel environment variables: `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY` (the publishable key).
