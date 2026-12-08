-- First verdict for each topic, logged from week 1 so the scorecard can compare it 30 days later.
-- Explainers are regenerated and overwrite legit_verdict, so the original is kept here.
create table if not exists verdict_log (
  topic_id bigint primary key references topics(id) on delete cascade,
  verdict text not null,
  confidence text,
  logged_at timestamptz default now()
);
alter table verdict_log enable row level security;
drop policy if exists "public read" on verdict_log;
create policy "public read" on verdict_log for select to anon, authenticated using (true);
grant select on verdict_log to anon, authenticated;
create index if not exists verdict_reviews_topic on verdict_reviews (topic_id);
create index if not exists verdict_reviews_breakout on verdict_reviews (breakout_id);
