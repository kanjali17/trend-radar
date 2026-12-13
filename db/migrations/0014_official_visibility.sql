-- A tier-1 AI lab's own launch, security or policy post shows before a second source picks it up
-- (DECISIONS.md, 2026-12-13). `official` is set by the trends job (jobs/importance.py official_post);
-- `visible` is the one visibility rule, so the app, RLS and the jobs can't drift apart.
alter table topics add column if not exists official boolean not null default false;
alter table topics add column if not exists visible boolean
  generated always as (source_count >= 2 or official) stored;
create index if not exists topics_visible_importance_idx on topics (importance desc) where visible;

drop policy if exists "public read" on topics;
create policy "public read" on topics for select to anon, authenticated
  using (visible and not hidden);

do $$
declare t text;
begin
  foreach t in array array['explainers','snapshots','topic_items','verdict_log']
  loop
    execute format('drop policy if exists "public read" on %I', t);
    execute format('create policy "public read" on %I for select to anon, authenticated '
                   'using (exists (select 1 from topics tp where tp.id = %I.topic_id and tp.visible))', t, t);
  end loop;
  foreach t in array array['signal_posts','topic_mood']
  loop
    execute format('drop policy if exists "public read" on %I', t);
    execute format('create policy "public read" on %I for select to anon, authenticated '
                   'using (exists (select 1 from topics tp where tp.id = %I.topic_id and tp.visible and not tp.hidden))', t, t);
  end loop;
end $$;

drop policy if exists "public read" on sources;
create policy "public read" on sources for select to anon, authenticated
  using ((topic_id is null and breakout_id is not null)
         or exists (select 1 from topics tp where tp.id = sources.topic_id and tp.visible));
