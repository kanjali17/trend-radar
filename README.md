# Since

Since filters AI and tech news for developers and students. For every story it answers three questions:
**what is it**, **is it real**, and **should I care**. Every generated sentence links to a stored source.

**Live:** https://trend-radar-indol.vercel.app

![Since: the Radar, a trend's cited breakdown, and the Signal](docs/demo.gif)

_Recorded from the live site by the manual `live-qa` workflow (`scripts/qa/live_qa.mjs`), which also checks every page at phone and desktop size._

The original spec is [CLAUDE.md](CLAUDE.md); [DECISIONS.md](DECISIONS.md) records every place the product has moved on
from it, and [HANDOFF.md](HANDOFF.md) is the map for a new contributor. The visual reference is [docs/ui-prototype.html](docs/ui-prototype.html).

## What is in the app

| Route | What it shows |
|---|---|
| `/` | The Radar: stories ranked by importance, must-knows first, with category chips, For you, search, follow, and the breakout rail |
| `/signal` | The Signal: what credible builders think of today's top trends, plus "From the labs", official posts from big companies |
| `/t/[slug]` | A trend: What is it (with an "Explain like I'm new" toggle and glossary), Should I care, Is it real, What builders think, the evidence file of numbered sources, timeline and related trends. A side panel over the Radar, or a full page on a direct visit |
| `/b/[id]` | A breakout post: why it is breaking out, claim check, sources |
| `/concepts` | Glossary terms the reader has opened |
| `/feed.xml` | RSS of the top trends; `?category=` filters |

**Accounts are optional.** Signed out, interests, follows, concepts, picked companies and "since your last visit" live in
localStorage. Signed in (Supabase Auth: GitHub, Google or an emailed link), the same keys sync to the reader's own
`user_state` rows, which row level security keeps private. Setup and the sync rules: [docs/accounts.md](docs/accounts.md).

The Scorecard page is hidden until 30 days of verdicts exist (mid-January 2027); the weekly job already logs them.

## Architecture

```
Free sources, every 3 hours (.github/workflows/trends.yml)
  HN (Algolia) · company newsrooms and blogs (RSS, sitemaps) · tech press and Techmeme (RSS)
  · creators' blogs and newsletters (RSS) · GitHub search · Hugging Face · arXiv
Paid, capped: X API v2 creator feeds (about 50 builders and reporters, 3 searches a day)
        │
        ▼
 jobs/run_trends.py   ingest → cluster (MiniLM embeddings + link keys) → heat → importance → snapshots
 jobs/run_explain.py  top topics: sources → primary text → Gemini strict JSON → drop anything uncited
        │
        ▼
 Supabase Postgres + pgvector ◄── signal.yml (daily 11:35 UTC): X posts + HN comments → voice filter → stance
                              ◄── breakouts.yml (hourly :40): HN (+ X once a day) → breakout ratio → claim check
                              ◄── scorecard.yml (Mondays): re-measure 30-day-old verdicts
        │  anon key, read-only RLS (plus each reader's own user_state rows)
        ▼
 Next.js 16 on Vercel (apps/web). It reads the DB only and never calls an LLM or a paid API.
```

- **LLM:** Google Gemini free tier through its OpenAI-compatible endpoint (`jobs/llm.py`) names topics and writes
  explainers, claim checks and stance labels. Calls are spaced `LLM_MIN_INTERVAL` seconds apart (default 4) and
  retried on 429/5xx; an outage skips work but does not fail the run. Any OpenAI-compatible provider works via
  `LLM_BASE_URL` / `LLM_MODEL` / `LLM_API_KEY`.
- **X:** official X API v2 only, never scraping. It feeds the creator feeds, the Signal, "From the labs" and one
  breakout search a day. X posts are one "social" source family with Bluesky and creators' own blogs, so social posts
  alone never make a topic visible, and they are never evidence for a verdict.
- **Off until their secrets exist:** Reddit (OAuth), Bluesky breakouts, xAI X Search (paid, keep off).

| Path | What |
|---|---|
| `jobs/fetchers/` | One fetcher per source, plus `hn_breakouts.py`, `x_breakouts.py`, `hn_voices.py`, `bluesky.py` |
| `jobs/config.py` | Feed lists: company blogs, press, creator blogs, sitemaps |
| `jobs/creators.py`, `jobs/run_creators.py` | The X creator list and its search |
| `jobs/cluster.py`, `jobs/links.py` | Clustering and link keys |
| `jobs/score.py`, `jobs/importance.py`, `jobs/actors.py`, `jobs/rank.py` | Heat, importance, the tier-1 and tier-2 company list, ranking |
| `jobs/explain.py`, `jobs/claimcheck.py`, `jobs/schemas.py` | Generation, plus the validation that drops anything unsourced |
| `jobs/voices.py`, `jobs/sentiment.py`, `jobs/labs.py` | The Signal: credibility rules, stance, official company accounts |
| `jobs/scorecard.py` | Weekly verdict reviews |
| `jobs/budget.py` | Spend guard; every paid call's cost is logged in `job_runs.cost_usd` |
| `jobs/prompts/*.md` | All LLM prompts |
| `db/migrations/` | Schema, RLS read policies, verdict log, `user_state` (0013) |
| `apps/web/` | The Next.js app; `lib/citations.ts` holds the one citation rule every page uses |

## How the numbers work

### Importance: what the Radar ranks by (`jobs/importance.py`)
Importance asks whether a builder would be worse off not knowing a story. It combines six parts:

| Part | Weight |
|---|---|
| Discussion: credible voices kept by the voice filter, or HN comment volume | 0.35 |
| Actor: a tier-1 company's own announcement scores highest; a story about one scores less | 0.15 |
| Event type: launch, security, product change, policy, drama, research, funding, evergreen | 0.15 |
| Attention: today's heat / 100 | 0.15 |
| Corroboration: independent source families | 0.10 |
| Substance: a primary source exists (company post, paper, repo, model) | 0.10 |

Freshness decays by event type (24h for drama, up to 96h for policy and security). A tier-1 company's confirmed
launch or security event is a **must-know** (80+) and sits at the top. For you keeps that order and boosts a story that
matches the reader's picks by at most ×1.5, so interests reorder stories but never lift a weak one over a strong one.

On a hand-picked golden set of stories a builder should not miss (Dec 8 to 12), importance put 15 of 16 visible golden
stories in the top 10, and heat put 9 of 16. CI runs this eval on every change. Full rules and floors: [docs/importance.md](docs/importance.md).

### Heat score (`jobs/score.py`)
Heat is one input to importance and drives the sparklines and velocity.

1. Each item's engagement (HN points + comments, GitHub stars, HF likes/upvotes, Reddit score) becomes a
   **percentile within its own source**, so 300 HN points and 3,000 GitHub stars are comparable.
2. `engagement_24h` is the sum of those percentiles over the topic's items from the last 24 hours.
3. `baseline_7d` is the mean daily engagement over the previous 7 days, with a floor of 0.5.
4. `heat_raw = engagement_24h / baseline_7d × (1 + 0.25 × (source_count − 1))`. Each extra independent source adds 25%.
5. Heat decays with the age of its items, and topics built on a single paper are discounted, so a lone arXiv or
   Hugging Face paper does not outrank a topic with real multi-source traction.
6. `heat_score` is the 0–100 percentile rank of `heat_raw` across visible topics. Velocity is the change since the
   last snapshot. Status is **rising** above +5, **fading** below −5, and otherwise **peaking**.

A topic is shown only once **two different sources** carry it, or when it is a tier-1 AI lab's own launch, security
or policy post (OpenAI, Anthropic, Google DeepMind and Google AI, Meta AI, xAI), labelled "Official post" until a second
source picks it up. Both rules live in one generated column, `topics.visible`, which RLS enforces too. Each news outlet counts as
its own source, and an HN link post counts as `hn:<linked site>`, so two threads about articles on two sites are two sources.

### Clustering (`jobs/cluster.py`)
Items that link to the same GitHub repo, arXiv paper or HF model always merge (link keys). Other items join
the nearest topic centroid when cosine similarity is ≥ 0.70, a value tuned on live data with `tune.yml`. Leftover
items are grouped with average-linkage clustering.

### Breakout ratio (`jobs/score.py`, `jobs/run_breakouts.py`)
```
breakout_ratio = engagement_in_first_6h / max(followers × 0.01, author_median_engagement, floor)
```
Engagement is likes + reposts/quotes + replies (X, Bluesky), or points + comments (HN). For items older than 6 hours the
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

**Hand-checked match rate (Dec 13, 2026):** 18 explainers and 10 breakout claim checks, 155 generated claims, 80 cited
sources (76 opened with HTTP 200; 4 Techmeme and Bloomberg pages blocked the checker with 403). Every claim cites a stored
source. Of the claims that could be judged, **139 of 141 are supported or partially supported by their cited source
(98.6%)**, and 117 of 141 are fully supported (83.0%); 14 couldn't be judged from the fetched excerpt, 13 of them on the
two press-only stories whose pages were blocked. Partial matches are mostly small added details in "Explain like I'm
new". Full results: [docs/reviews/2026-12-13-citation-handcheck.md](docs/reviews/2026-12-13-citation-handcheck.md)
(the Dec 10 check, 98.9% of 89 claims, is in [docs/reviews/2026-12-10-citation-handcheck.md](docs/reviews/2026-12-10-citation-handcheck.md)).
Re-run with the manual `citation-audit` workflow.

## Monthly cost

**About $47 a month, all of it X API reads, under a $50 cap set in the X Developer Console.** Everything else runs on free tiers.

| Item | Cost | Limit and where it is enforced |
|---|---|---|
| X API v2: Signal (6 trends × 25 posts a day), "From the labs", one breakout search a day, author lookups cached 30 days | about $42/mo | $50/mo console cap; per-run caps (`SIGNAL_RUN_CAP_USD` $2.50, `BREAKOUT_RUN_CAP_USD` $1) |
| X API v2: creator feeds (3 searches a day × 10 posts, `X_CREATOR_HOURS`, `X_CREATOR_POSTS`; `X_CREATORS=0` turns it off) | about $5.50/mo | its own run cap, plus the shared budget |
| Gemini free tier (naming, explainers, claim checks, stance) | $0 | Google's quotas; calls spaced by `LLM_MIN_INTERVAL` |
| HN, RSS, arXiv, Hugging Face, GitHub search | $0 | public rate limits; fetchers read the last 24-48h only |
| Supabase, Vercel Hobby, GitHub Actions | $0 | free plans (Vercel Hobby caps deploys per day) |

Every paid call checks month-to-date spend in `job_runs.cost_usd` against `MONTHLY_BUDGET_USD` (default 85) and skips
when it is over. The console cap is the tighter limit. `formal/Budget.tla` model-checks that the cap can be passed by
at most one call per running job, plus one per run killed after the provider billed it. Tripling the creator feed (30 posts a search) costs about $14/mo and would need the
console cap raised to about $60.

## Reliable scheduling

GitHub's `schedule:` trigger is best-effort: runs are often delayed or dropped. So Supabase's own scheduler
(`pg_cron` + `pg_net`, free on every plan) also fires each workflow through `workflow_dispatch`:

| Job | pg_cron name | Schedule (UTC) |
|---|---|---|
| trends | `trends-dispatch` | `15 */3 * * *` |
| breakouts | `breakouts-dispatch` | `40 * * * *` |
| scorecard | `scorecard-dispatch` | `30 6 * * 1` |
| signal | `signal-dispatch` | `35 11 * * *` |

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
SUPABASE_DB_URL=... python -m jobs.run_trends        # ingest + cluster + heat + importance
SUPABASE_DB_URL=... GEMINI_API_KEY=... python -m jobs.run_explain
SUPABASE_DB_URL=... GEMINI_API_KEY=... python -m jobs.run_breakouts
SUPABASE_DB_URL=... python -m jobs.run_scorecard

cd apps/web && npm ci && npm run dev                 # copy the repo-root .env.example to .env.local
npm run lint && npx next typegen && npx tsc --noEmit && npm test && npm run build   # what CI runs
```

Never set `X_API_BEARER_TOKEN` or `XAI_API_KEY` locally unless you mean to spend money.

## Secrets

GitHub Actions secrets:

| Secret | Needed for |
|---|---|
| `SUPABASE_DB_URL` | All jobs. Supabase → Connect → Session pooler connection string |
| `GEMINI_API_KEY` | Naming, explainers, claim checks, stance. Free key from https://aistudio.google.com/apikey |
| `X_API_BEARER_TOKEN` | Paid: creator feeds, Signal, From the labs, X breakouts (skipped if unset) |
| `GH_DISPATCH_TOKEN` | Fine-grained PAT that pg_cron uses to dispatch workflows (see above) |
| `GH_SEARCH_TOKEN` | Optional PAT; the built-in Actions token works |
| `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`, `REDDIT_USER_AGENT` | Reddit OAuth (optional, not set) |
| `BLUESKY_HANDLE`, `BLUESKY_APP_PASSWORD` | Bluesky breakouts (optional, not set) |
| `XAI_API_KEY` | Optional, paid: xAI X Search. Keep unset |

Actions variables: `MONTHLY_BUDGET_USD`, `SIGNAL_TOPICS`, `SIGNAL_X_POSTS`, `X_BREAKOUTS`, `X_BREAKOUT_HOURS`,
`X_CREATORS`, `X_CREATOR_HOURS`, `X_CREATOR_POSTS`.

Vercel environment variables: `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY` (the publishable key).
Sign-in providers are turned on in the Supabase dashboard; see [docs/accounts.md](docs/accounts.md).
