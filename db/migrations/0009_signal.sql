-- The Signal: credible posts per topic, their stance, and each topic's daily mood.
-- Idempotent: safe to re-run.

-- Author profiles, cached so repeat voices cost nothing (X charges $0.01 per user read).
-- Private: the app shows the name, role and reasons copied onto signal_posts.
create table if not exists voice_authors (
  source text not null,                -- x | hn | bsky
  author_id text not null,             -- X user id, HN username
  handle text not null,
  name text, bio text,
  followers int, following int, listed int, karma int,
  created_at timestamptz, verified_type text,
  fetched_at timestamptz default now(),
  primary key (source, author_id)
);
alter table voice_authors enable row level security;
revoke select on voice_authors from anon, authenticated;

-- Posts that passed the voice filter, one row per topic and post.
create table if not exists signal_posts (
  id bigserial primary key,
  topic_id bigint not null references topics(id) on delete cascade,
  source text not null,
  external_id text not null,
  url text not null,
  text text not null,
  author_handle text not null,
  author_name text,
  role text,
  tier text check (tier in ('known', 'practitioner', 'established')),
  credibility real,
  sourced boolean default false,
  reasons text[] default '{}',
  stance text check (stance in ('positive', 'mixed', 'skeptical', 'neutral')),
  stance_quote text,                   -- words from the post that back the stance label
  likes int, reposts int, replies int,
  posted_at timestamptz,
  captured_at timestamptz default now(),
  unique (topic_id, source, external_id)
);
create index if not exists signal_posts_topic on signal_posts (topic_id, captured_at desc);

-- Credibility-weighted stance shares per topic per day, plus what the filter dropped.
create table if not exists topic_mood (
  topic_id bigint not null references topics(id) on delete cascade,
  day date not null,
  positive real default 0, mixed real default 0, skeptical real default 0, neutral real default 0,
  kept int default 0,
  seen int default 0,
  receipt jsonb default '{}',          -- {"bait": 41, "spam": 12, ...}
  sources jsonb default '{}',          -- {"x": 25, "hn": 18}: posts read per source
  primary key (topic_id, day)
);

-- One row per Signal run, for the "we read N posts" receipt on the feed.
create table if not exists signal_runs (
  id bigserial primary key,
  ran_at timestamptz default now(),
  seen int, kept int,
  receipt jsonb default '{}',
  sources jsonb default '{}'
);

do $$
declare t text;
begin
  foreach t in array array['signal_posts','topic_mood']
  loop
    execute format('alter table %I enable row level security', t);
    execute format('drop policy if exists "public read" on %I', t);
    execute format('create policy "public read" on %I for select to anon, authenticated '
                   'using (exists (select 1 from topics tp where tp.id = %I.topic_id and tp.source_count >= 2 and not tp.hidden))', t, t);
  end loop;
end $$;
alter table signal_runs enable row level security;
drop policy if exists "public read" on signal_runs;
create policy "public read" on signal_runs for select to anon, authenticated using (true);
grant select on signal_posts, topic_mood, signal_runs to anon, authenticated;
