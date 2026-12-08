-- Trend Radar schema (spec section 4).
create extension if not exists vector;

create table if not exists items (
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

create table if not exists topics (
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

create table if not exists topic_items (
  topic_id bigint references topics(id) on delete cascade,
  item_id bigint references items(id) on delete cascade,
  primary key (topic_id, item_id)
);

create table if not exists snapshots (
  topic_id bigint references topics(id) on delete cascade,
  taken_at timestamptz default now(),
  heat_score real,
  primary key (topic_id, taken_at)
);

create table if not exists sources (
  id bigserial primary key,
  topic_id bigint references topics(id) on delete cascade,
  breakout_id bigint,
  kind text check (kind in ('origin','primary','discussion','x_post')),
  title text, site text, author text, url text not null,
  published_at timestamptz,
  engagement text,
  captured_at timestamptz default now(),
  available boolean default true
);

create table if not exists explainers (
  topic_id bigint primary key references topics(id) on delete cascade,
  summary jsonb,
  eli5 jsonb,
  affects text,
  action text check (action in ('try','read','skip')),
  action_label text, action_url text, action_meta text, action_reason text,
  legit_verdict text check (legit_verdict in ('verified','mixed','mostly_hype','too_early')),
  legit_confidence text check (legit_confidence in ('low','medium','high')),
  legit_rows jsonb,
  takes jsonb,
  timeline jsonb,
  glossary jsonb,
  related_topic_ids bigint[],
  model text, cost_usd numeric, generated_at timestamptz default now()
);

create table if not exists breakouts (
  id bigserial primary key,
  item_id bigint references items(id),
  breakout_ratio real,
  hourly_engagement jsonb,
  claim_summary text,
  verdict text check (verdict in ('checks_out','overstated','unverified','false')),
  claim_rows jsonb,
  context text,
  topic_id bigint references topics(id),
  detected_at timestamptz default now()
);

create table if not exists verdict_reviews (
  id bigserial primary key,
  topic_id bigint references topics(id),
  breakout_id bigint references breakouts(id),
  verdict_then text,
  outcome_now text check (outcome_now in ('stuck','faded','too_early','held','overstated')),
  evidence text, evidence_url text,
  reviewed_at timestamptz default now()
);

create table if not exists job_runs (
  id bigserial primary key, job text, started_at timestamptz, finished_at timestamptz,
  ok boolean, items_fetched int, cost_usd numeric, error text
);

-- Indexes the pipeline and the web app query by.
create index if not exists items_fetched_at_idx on items (fetched_at);
create index if not exists items_posted_at_idx on items (posted_at);
create index if not exists topic_items_item_idx on topic_items (item_id);
create index if not exists topics_visible_heat_idx on topics (heat_score desc) where source_count >= 2;
create index if not exists sources_topic_idx on sources (topic_id);
create index if not exists job_runs_job_started_idx on job_runs (job, started_at desc);
