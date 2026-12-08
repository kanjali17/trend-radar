# Trend Radar

Filters AI and tech news for developers and students: what is heating up, whether it is real,
and whether you should care. The full spec is in [CLAUDE.md](CLAUDE.md); the visual reference
is [docs/ui-prototype.html](docs/ui-prototype.html).

## Status: Phase 1 (data pipeline)

```
HN · Reddit · GitHub · Hugging Face · arXiv
        │  every 3 hours (.github/workflows/trends.yml)
        ▼
ingest (upsert by source+external_id) → embed (MiniLM-L6, 384d) → cluster → heat score → snapshots
        ▼
Supabase Postgres + pgvector (db/migrations)
```

- **Clustering** (`jobs/cluster.py`): items that link to the same GitHub repo, arXiv paper or
  HF model always merge. Otherwise an item joins the nearest topic centroid at cosine ≥
  `CLUSTER_THRESHOLD`; leftovers are grouped with average-linkage clustering.
- **Heat** (`jobs/score.py`): engagement is a percentile within each source, summed over 24h,
  divided by the previous 7-day daily mean (floor 0.5), boosted 25% per extra source, then
  ranked 0–100 across visible topics. Velocity and status come from the last snapshot.
- **Visibility**: topics on only one source stay hidden (RLS policy on `topics`).

## Run it

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r jobs/requirements-dev.txt
python -m pytest -q jobs/tests                       # unit tests, fixtures only
python -m jobs.run_trends --dry-run --runs 2         # live free sources, in-memory store
SUPABASE_DB_URL=... python scripts/migrate.py         # create tables
SUPABASE_DB_URL=... python -m jobs.run_trends        # live run into Supabase
```

## GitHub Actions secrets

| Secret | Needed for |
|---|---|
| `SUPABASE_DB_URL` | Live runs. Supabase → Connect → Session pooler connection string |
| `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`, `REDDIT_USER_AGENT` | Reddit OAuth (optional; falls back to public JSON) |
| `GH_SEARCH_TOKEN` | Optional PAT; the built-in Actions token works for search |
