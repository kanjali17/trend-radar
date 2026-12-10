# Trend Radar — project context for Claude Code

Trend Radar is a web app that filters AI and tech news for developers and students. It shows what is heating up, whether it is real, and whether you should care, and it links every claim to its source.

This file is the full spec. Read it before writing code. Build in the phases listed under "Build plan". Finish and verify each phase before you start the next one.

---

## 1. Product

### Who it is for
Developers and students who want to keep up with AI without living on X. The first user is the author of this repo.

### Every trend answers three questions
1. **What is it?** A two-sentence TL;DR with citations, plus an "Explain like I'm new" version.
2. **Is it real?** A legit check that compares the claims in the hype with the primary sources.
3. **Should I care?** Who it affects, plus exactly one action: **Try it** (link + setup time), **Read it** (link + reading time), or **Skip it** (one-line reason).

### v1 features
- **Radar (home):** ranked trending topics with heat score, movement, sparkline, legit badge, action chip and an "Affects you" tag.
- **Breakout posts rail:** individual posts (often from small accounts) that get far more traction than the author usually does. Each one gets a claim check and a link to the original post.
- **Trend page:** TL;DR, Should I care, heat chart, legit check, key takes, grouped sources, timeline, glossary, related trends.
- **Breakout post page:** the post, why it is breaking out, a claim check, sources, context.
- **Hype scorecard (weekly):** revisits trends from 30 days ago. Did they stick, fade, or are they still too early? Also tracks how often the original verdict held up.
- **My concepts:** glossary terms the user has opened, grouped by area.
- **Interests + For you:** the user picks interests once; matching trends get "Affects you".
- **Categories:** Models, Tools, Research, Companies, Drama.

### Out of scope for v1
Share cards, user accounts, comments, a native mobile app, real-time streaming.

### Hard rules
- **Every generated sentence, legit-check row and take must cite a stored source.** If something has no source, don't show it.
- **No scraping X through a logged-in browser or account automation.** X data comes only from the official X API or xAI's X Search tool.
- **Hide topics that appear on only one source** until a second source picks them up.
- **Never present a verdict without a source.** If there aren't enough sources, the verdict is "Too early".
- Store follow/interests/concepts in localStorage (no accounts in v1).

---

## 2. Data sources

| Source | Use | Access | Cost (Dec 2026) |
|---|---|---|---|
| Hacker News | Trend signal, best discussions | Firebase API `https://hacker-news.firebaseio.com/v0/` (topstories, item) and Algolia `https://hn.algolia.com/api/v1/search` | Free |
| Reddit (r/MachineLearning, r/LocalLLaMA, r/singularity) | Trend signal, best discussions | Official Reddit API with an OAuth app | Free tier with rate limits |
| GitHub | Trend signal, primary source, Try it links | GitHub REST search API (repos created/pushed recently, sorted by stars), with a token. There is no official Trending API. | Free |
| Hugging Face | Trend signal, primary source | Hub API for models (trending sort) and daily papers endpoint. Check current query params in the HF docs. | Free |
| arXiv | Primary source, legit check | `http://export.arxiv.org/api/query` | Free |
| Lab blogs / newsletters | Where it started, timeline | RSS feeds (keep a config list) | Free |
| xAI API, X Search tool | Key takes, notable X posts, breakout candidates | Responses API `https://api.x.ai/v1/responses`, `tools: [{"type": "x_search"}]`, model `grok-4.3` | $5 per 1,000 posts fetched, $10 per 1,000 profiles fetched, plus tokens ($1.25 in / $2.50 out per 1M on grok-4.3) |
| X API v2 (pay-per-use) | Raw posts with public_metrics, author follower counts, original post URLs | Recent search with `tweet.fields=public_metrics,created_at,author_id`, `expansions=author_id`, `user.fields=public_metrics,username,name` | $0.005 per post read, $0.010 per user read; 3M post reads/month cap |

Confirm exact endpoints and params against the current docs before you implement. Prices change:
- xAI: https://docs.x.ai/developers/pricing and https://docs.x.ai/developers/tools/x-search
- X API: https://docs.x.com/x-api/getting-started/pricing

The xAI Responses API is OpenAI-compatible, so the `openai` Python SDK works with `base_url="https://api.x.ai/v1"`. Responses report their cost (`usage.cost_in_usd_ticks`; divide by 1e10 for USD). Log the cost of every call.

---

## 3. Architecture

```
Free sources (HN, Reddit, GitHub, HF, arXiv, RSS)
        │  every 3 hours
        ▼
1. Ingest ───────────────► Postgres (Supabase + pgvector)
        ▼                      items, topics, snapshots,
2. Cluster + score ──────►     sources, explainers,
        ▼                      breakouts, verdict_reviews
3. Generate explainers ──►
   ▲          ▲
   │          └── Primary sources (papers, repos, docs)
   └───────────── X via xAI X Search (takes, notable posts)

Separate hourly job: Breakout posts (X) → breakout ratio → claim check → DB
Weekly job: Hype scorecard (re-check 30-day-old topics with free sources)

4. Next.js app on Vercel reads from the DB only. It never calls paid APIs.
```

### Tech stack
| Layer | Choice |
|---|---|
| Frontend | Next.js (App Router) + TypeScript + Tailwind + shadcn/ui, deployed on Vercel |
| Charts | Recharts (sparklines, heat chart, scorecard) |
| Jobs | Python 3.12 scripts run by GitHub Actions cron |
| Database | Supabase Postgres + pgvector |
| Embeddings | Small sentence-transformers model run locally in the job (e.g. all-MiniLM-L6-v2, 384 dims), or an embeddings API |
| LLM | grok-4.3 via xAI for X Search and generation (any cheap model is fine for summaries) |

### Suggested repo layout
```
/apps/web            Next.js app
/jobs                Python pipeline
  /fetchers          hn.py, reddit.py, github.py, hf.py, arxiv.py, rss.py, x_breakouts.py
  cluster.py         embeddings + topic clustering
  score.py           heat, velocity, breakout ratio
  explain.py         explainer + legit check + takes generation
  claimcheck.py      breakout claim checks
  scorecard.py       weekly verdict reviews
  run_trends.py      entrypoint (3-hourly)
  run_breakouts.py   entrypoint (hourly)
  run_scorecard.py   entrypoint (weekly)
/db/migrations       SQL
/.github/workflows   trends.yml, breakouts.yml, scorecard.yml
/docs                ui-prototype.html (visual reference), this spec
```

---

## 4. Data model (Postgres)

```sql
create extension if not exists vector;

create table items (
  id bigserial primary key,
  source text not null,              -- hn | reddit | github | hf | arxiv | rss | x
  external_id text not null,
  url text not null,
  title text,
  body text,
  author text,
  author_followers int,
  likes int, reposts int, comments int, score int, stars int, views bigint,
  posted_at timestamptz,
  fetched_at timestamptz default now(),
  embedding vector(384),
  unique (source, external_id)
);

create table topics (
  id bigserial primary key,
  slug text unique not null,
  name text not null,
  one_liner text,
  category text check (category in ('Models','Tools','Research','Companies','Drama')),
  first_seen timestamptz default now(),
  heat_score real default 0,
  velocity real default 0,
  status text check (status in ('rising','peaking','fading')),
  source_count int default 0,
  interest_tags text[] default '{}',
  centroid vector(384),
  updated_at timestamptz default now()
);

create table topic_items (
  topic_id bigint references topics(id) on delete cascade,
  item_id bigint references items(id) on delete cascade,
  primary key (topic_id, item_id)
);

create table snapshots (
  topic_id bigint references topics(id) on delete cascade,
  taken_at timestamptz default now(),
  heat_score real,
  primary key (topic_id, taken_at)
);

create table sources (
  id bigserial primary key,
  topic_id bigint references topics(id) on delete cascade,
  breakout_id bigint,
  kind text check (kind in ('origin','primary','discussion','x_post')),
  title text, site text, author text, url text not null,
  published_at timestamptz,
  engagement text,                   -- display string e.g. "612 comments"
  captured_at timestamptz default now(),
  available boolean default true
);

create table explainers (
  topic_id bigint primary key references topics(id) on delete cascade,
  summary jsonb,        -- [{text, source_ids:[..]}]
  eli5 jsonb,           -- [{text, source_ids:[..]}]
  affects text,
  action text check (action in ('try','read','skip')),
  action_label text, action_url text, action_meta text, action_reason text,
  legit_verdict text check (legit_verdict in ('verified','mixed','mostly_hype','too_early')),
  legit_confidence text check (legit_confidence in ('low','medium','high')),
  legit_rows jsonb,     -- [{claim, finding, status:'ok'|'warn'|'false', source_ids:[..]}]
  takes jsonb,          -- [{side:'bull'|'bear', text, author, role, source_id}]
  timeline jsonb,       -- [{date, event, source_id}]
  glossary jsonb,       -- [{term, definition}]
  related_topic_ids bigint[],
  model text, cost_usd numeric, generated_at timestamptz default now()
);

create table breakouts (
  id bigserial primary key,
  item_id bigint references items(id),
  breakout_ratio real,
  hourly_engagement jsonb,
  claim_summary text,
  verdict text check (verdict in ('checks_out','overstated','unverified','false')),
  claim_rows jsonb,     -- [{claim, finding, status, source_ids:[..]}]
  context text,
  topic_id bigint references topics(id),
  detected_at timestamptz default now()
);

create table verdict_reviews (
  id bigserial primary key,
  topic_id bigint references topics(id),
  breakout_id bigint references breakouts(id),
  verdict_then text,
  outcome_now text check (outcome_now in ('stuck','faded','too_early','held','overstated')),
  evidence text, evidence_url text,
  reviewed_at timestamptz default now()
);

create table job_runs (
  id bigserial primary key, job text, started_at timestamptz, finished_at timestamptz,
  ok boolean, items_fetched int, cost_usd numeric, error text
);
```

Run the jobs with the Supabase service-role key. The web app reads with the anon key through RLS read-only policies.

---

## 5. Pipeline logic

### Ingest (every 3 hours)
- Fetch the last 24–48 hours from each free source. Upsert into `items` by `(source, external_id)`.
- Use idempotent upserts so a job can be re-run safely after a crash.

### Cluster
- Embed `title + first 500 chars of body`.
- Assign each new item to the nearest topic centroid if cosine similarity ≥ ~0.75 (tune this). Otherwise start a candidate topic.
- Update centroids. Name new topics with one cheap LLM call (name, one-liner, category).
- `source_count` = distinct sources among a topic's items. **Show only topics with `source_count >= 2`.**

### Heat score
```
engagement_24h = Σ over items in last 24h of normalized engagement per source
                 (z-score or percentile within each source, so HN points and GitHub stars are comparable)
baseline_7d    = mean daily engagement over the previous 7 days (min floor to avoid divide-by-zero)
heat_raw       = (engagement_24h / baseline_7d) × (1 + 0.25 × (source_count − 1))
heat_score     = 0–100 via percentile rank across active topics
velocity       = heat_score − previous snapshot's heat_score
status         = rising if velocity > +5, fading if < −5, else peaking
```
Save a `snapshots` row every run. Sparklines come from snapshots.

### Explainers (only for top ~10 topics, only when new or heat jumped > 15 points; cache ≥ 12h)
1. Sort the topic's item links into `sources` by kind: origin (earliest announcement), primary (paper/repo/docs/model card), discussion (top HN/Reddit threads), x_post.
2. Call xAI X Search for the topic: ask for the most-engaged posts with clear opinions, bullish and skeptical. Cap the posts returned (around 20). Store each post as an `x_post` source.
3. Fetch the primary source text (arXiv abstract + intro, README, model card).
4. One generation call that returns **strict JSON** matching the `explainers` columns. Pass it the numbered sources and require a `source_ids` array on every sentence/row/take. Validate with Pydantic; retry once on invalid JSON; drop any element whose source_ids are not in the provided set.
5. Pick `action`: `try` if there is a runnable demo/repo/quickstart; `read` if the main value is a paper or explainer; `skip` with a reason if it only matters to a narrow audience.
6. Tag `interest_tags` from a fixed list (python, llm-apps, computer-vision, robotics, mobile, infra, startups, research, policy).

### Breakout posts (hourly)
1. Pull high-engagement recent posts matching AI/tech keywords (X API recent search or xAI X Search). Store them as `items` with `source='x'`.
2. `breakout_ratio = engagement_in_first_6h / max(author_followers × 0.01, author_median_engagement, floor)`. Cache author follower counts for 7 days.
3. Keep the top 10 per day that clear a minimum engagement floor (for example 2,000 likes).
4. Claim check: extract the post's claims, find the linked primary source (paper, repo, proof, demo, expert replies), and generate `claim_rows` + `verdict` as strict JSON with source_ids. With no primary source, the verdict is `unverified` and the UI states what's missing.
5. Link the breakout to a topic if its embedding matches one.

### Hype scorecard (weekly)
For topics and breakouts from ~30 days ago, re-measure discussion volume, GitHub stars, follow-up papers and adoption with the free sources. Write `verdict_reviews` and compute: stuck / faded / too early counts, and "original verdicts held up: N of M". **Start logging verdicts from week 1**, because this needs 30 days of history.

---

## 6. UI spec

Visual reference: `docs/ui-prototype.html`, a static, animated mockup filmed for the walkthrough video. Copy its look (layout, colours, typography, components), not its code: it uses a `setTime()` animation harness that does not belong in the real app.

### Style
- Dark background `#0a0f1d`, cards `#10172a` with border `#1c2540`, radius 12px.
- Heat accent: blue `#4f8cff` → orange `#ff8a3d` gradient.
- Verdict colours only: green `#3ddc84` (verified / checks out), amber `#ffbe46` (mixed / overstated), red `#ff6b6b` (mostly hype / false), grey `#a9b3cc` (too early / unverified).
- Inter for text, a monospace font for numbers and scores.
- Subtle motion: cards fade in, sparklines draw left to right.

### Screen 1: Radar `/`
- **Top bar:** logo, nav (Radar, Scorecard, My concepts), "Updated N min ago" with a live dot (amber if older than 6h), search, range toggle (24h/7d/30d), Interests button.
- **Hero:** fastest-rising topic: name, one-liner, heat, large sparkline, legit badge, action chip, "Affects you".
- **Chips:** All, For you, Models, Tools, Research, Companies, Drama.
- **Trend list (≈70% width):** rank + movement (▲n / ▼n / NEW), name, one-liner, 7-day sparkline, heat 0–100 with bar, legit badge, action chip, "Affects you". Hover shows the top take. Click opens the Trend page.
- **Breakout rail (≈30% width):** avatar, name, handle, follower count, "Small account" tag, first line of the post, likes/reposts/views, breakout ratio ("41x their usual reach"), claim badge (Checks out / Overstated / Unverified / False). Clicking the card opens the Breakout page; an "Open post ↗" link goes to X.
- **Fading** section at the bottom, collapsed.

### Screen 2: Trend page `/t/[slug]`
On desktop, it opens as a right-side panel over the Radar (intercepting route); a direct visit renders a full page. Sections:
1. Header: name, category, status pill, heat, first seen, source count, Follow, "Affects you".
2. **What is it?** TL;DR with numbered citation chips [1] [2]. Clicking a chip scrolls to and highlights that source. "Explain like I'm new" toggle; glossary terms open popovers (and get saved to My concepts).
3. **Should I care?** "Matters to: …" + one action card (Try it / Read it / Skip it) with a button or reason.
4. Heat chart (30 days) with event dots linking to their source.
5. **Is it real?** Verdict + confidence; rows of "What people are saying" vs "What the source shows", each with an icon and a citation.
6. Key takes: Bullish / Skeptical columns, author + role + "Open post ↗". "Who's talking" bar.
7. **Sources**, numbered to match the citations, grouped: Where it started · Primary source · Best discussions · Notable posts on X. Each row: number, title, site, date/engagement, "Open ↗" (new tab).
8. Timeline (each event linked), Glossary, Related trends.

### Screen 3: Breakout post page `/b/[id]`
The post (author, followers, time, engagement, "Open on X ↗") → Why it's breaking out (ratio + engagement-per-hour bars) → Claim check (verdict, claims vs verified, citations) → Sources → Context explainer + link to the related trend.

### Screen 4: Hype scorecard `/scorecard`
Summary tiles (stuck, faded, still too early, verdicts held N/M) and a table: Trend · Verdict then · Outcome now · Evidence. Also last month's breakout claims and whether they held.

### Screen 5: My concepts `/concepts`
Opened glossary terms grouped by area, each with its definition and the trends it appeared in (localStorage).

### States
Skeleton loaders; amber stale timestamp; "Too early to judge" for thin topics; "Unverified: no proof or paper linked" for breakout claims; "Post no longer available (captured <date>)" for deleted posts; friendly empty filters.

### Mobile
Breakout rail becomes a horizontal swipe row under the hero; cards go full width; legit rows stack; citations open a bottom sheet.

---

## 7. Environment variables
```
SUPABASE_URL=
SUPABASE_SERVICE_ROLE_KEY=      # jobs only
NEXT_PUBLIC_SUPABASE_URL=
NEXT_PUBLIC_SUPABASE_ANON_KEY=
XAI_API_KEY=
X_API_BEARER_TOKEN=
GITHUB_TOKEN=
REDDIT_CLIENT_ID=
REDDIT_CLIENT_SECRET=
REDDIT_USER_AGENT=trend-radar/0.1 by <username>
MONTHLY_BUDGET_USD=85
```
Never commit secrets. Use `.env.local` for the web app and GitHub Actions secrets for the jobs.

---

## 8. Cost guardrails (target ≈ $85/month, lean ≈ $50)
- X Search for takes: top 10 topics × ~20 posts once a day ≈ $30/mo.
- Breakout posts: 4 runs/day × 25 posts ≈ $15/mo, plus profiles up to ≈ $30/mo.
- Tokens ≈ $12/mo. Everything else is on free tiers.
- Set spending limits in the xAI console and the X Developer Console.
- Record `cost_usd` in `job_runs`. If month-to-date spend exceeds `MONTHLY_BUDGET_USD`, skip paid calls and log a warning.
- Note: X API signup credits apply to the X API, not to xAI X Search.

---

## 9. Build plan (acceptance criteria per phase)

**Phase 1 — Data pipeline.** Repo, Supabase, migrations, fetchers for HN/Reddit/GitHub/HF/arXiv, clustering, heat, snapshots, 3-hourly Action.
✅ Done when: a manual run fills `topics` with ≥10 multi-source topics with sensible names, and a re-run doesn't create duplicates.

**Phase 2 — Radar UI.** Top bar, hero, chips, trend list, sparklines, loading/stale/empty states, deployed to Vercel.
✅ Done when: the live URL shows real topics from the DB and the category chips filter correctly.

**Phase 3 — Trend pages with sources.** Source sorting, X Search takes, primary-source fetch, explainer JSON with citations, legit check, Should I care, Trend page.
✅ Done when: every sentence, row and take on 10 trend pages has a working citation link, and invalid/unsourced output is dropped, not shown.

**Phase 4 — Breakout posts.** Hourly job, breakout ratio, claim check, rail + Breakout page.
✅ Done when: the rail shows up to 10 posts/day with correct ratios and working "Open post" links, and claim checks cite sources.

**Phase 5 — Usefulness.** Interests sheet + For you, My concepts, Hype scorecard page, search, follow, mobile pass.
✅ Done when: For you filters by chosen interests, concepts persist across reloads, and the scorecard renders (with a placeholder until 30 days of data exist).

**Phase 6 — Launch.** README with demo GIF, architecture, how heat and breakout ratio work, verdict accuracy, monthly cost.

### Quality checks before launch
Hand-check 20 explainers and 10 breakout claim checks against their sources. Confirm every citation opens the right page. Report the match rate in the README.

---

## 10. Working agreements for Claude Code
- Work one phase at a time. At the end of each phase, run the acceptance check and report what passed.
- Keep LLM prompts in `/jobs/prompts/*.md`, and Pydantic schemas next to the code that uses them.
- Write unit tests for heat score, breakout ratio, clustering thresholds and JSON validation (unsourced elements get dropped).
- Use fixtures (saved API responses) in tests; never hit paid APIs in tests or CI.
- Ask before adding a paid service or raising per-run API limits.
- Follow CONTRIBUTING.md: claim work in the Agent coordination issue (#4), one small PR per idea, and merge your own PR once CI is green and a separate review and QA pass.
- Log choices in DECISIONS.md and review rounds in docs/reviews/. docs/ROADMAP.md says where things stand.
