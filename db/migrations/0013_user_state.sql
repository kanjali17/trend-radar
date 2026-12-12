-- Per-user state for signed-in readers (DECISIONS.md, 2026-12-12 accounts).
-- One row per user per key: interests, follows, concepts, picked companies, saved stories,
-- accepted Recall labels, visit state. The browser keeps a copy in localStorage and syncs here.

-- Supabase provides the auth schema. Plain Postgres (CI, a local test database) does not,
-- so create the smallest stand-in: auth.users and auth.uid() reading the JWT subject the same
-- way Supabase does. On Supabase the schema exists and this block does nothing.
do $$
begin
  if not exists (select 1 from pg_namespace where nspname = 'auth') then
    create schema auth;
    create table auth.users (id uuid primary key);
    create function auth.uid() returns uuid language sql stable as
      $f$ select nullif(current_setting('request.jwt.claim.sub', true), '')::uuid $f$;
  end if;
end $$;

create table if not exists user_state (
  user_id uuid not null references auth.users(id) on delete cascade,
  -- The keys the app syncs (SYNCED_KEYS in apps/web/lib/merge.ts), so one reader can't fill the database.
  key text not null check (key in ('tr.interests', 'tr.follows', 'tr.concepts', 'tr.visit', 'tr.seen',
    'tr.onboarded', 'tr.signalRead', 'tr.caughtUp', 'tr.companies', 'tr.savedStories', 'tr.recallTopics', 'tr.stack')),
  value jsonb not null check (pg_column_size(value) <= 262144),
  updated_at timestamptz not null default now(),
  primary key (user_id, key)
);

alter table user_state enable row level security;

-- Each signed-in reader sees and changes only their own rows. Anonymous visitors see nothing.
-- The public "read everything" grant in 0002 covers this table too, so revoke it first.
revoke all on user_state from anon, authenticated;
grant select, insert, update, delete on user_state to authenticated;

drop policy if exists "own rows" on user_state;
create policy "own rows" on user_state for all to authenticated
  using (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()));
