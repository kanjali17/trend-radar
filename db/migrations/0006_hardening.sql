-- Hardening: stop anon from reading rows of hidden topics, hide job tracebacks, dedupe breakouts.
-- Idempotent: safe to re-run.

-- (a) Child tables follow the topic rule (source_count >= 2). Breakout-only sources stay readable.
do $$
declare t text;
begin
  foreach t in array array['explainers','snapshots','topic_items']
  loop
    execute format('drop policy if exists "public read" on %I', t);
    execute format('create policy "public read" on %I for select to anon, authenticated '
                   'using (exists (select 1 from topics tp where tp.id = %I.topic_id and tp.source_count >= 2))', t, t);
  end loop;
end $$;

drop policy if exists "public read" on sources;
create policy "public read" on sources for select to anon, authenticated
  using ((topic_id is null and breakout_id is not null)
         or exists (select 1 from topics tp where tp.id = sources.topic_id and tp.source_count >= 2));

-- verdict_log also keys on topic_id.
drop policy if exists "public read" on verdict_log;
create policy "public read" on verdict_log for select to anon, authenticated
  using (exists (select 1 from topics tp where tp.id = verdict_log.topic_id and tp.source_count >= 2));

-- (b) job_runs: only the columns the web app reads. error (tracebacks) and cost stay private.
revoke select on job_runs from anon, authenticated;
grant select (job, ok, started_at, finished_at) on job_runs to anon, authenticated;

-- (c) One breakout per item. Keep the earliest id; move dependents onto it.
update verdict_reviews v set breakout_id = k.keep_id
  from (select id, min(id) over (partition by item_id) as keep_id from breakouts where item_id is not null) k
 where v.breakout_id = k.id and k.id <> k.keep_id;

-- Re-point sources, then drop any that would now duplicate a source the kept breakout already has.
update sources s set breakout_id = k.keep_id
  from (select id, min(id) over (partition by item_id) as keep_id from breakouts where item_id is not null) k
 where s.breakout_id = k.id and k.id <> k.keep_id;
delete from sources s using sources o
 where s.breakout_id is not null and s.breakout_id = o.breakout_id and s.url = o.url and s.id > o.id;

delete from breakouts b using breakouts o
 where b.item_id is not null and b.item_id = o.item_id and b.id > o.id;

create unique index if not exists breakouts_item_id_key on breakouts (item_id);
