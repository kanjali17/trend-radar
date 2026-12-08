-- Row level security: the web app reads with the anon key, read-only.
-- Jobs connect as the service role / postgres owner, which bypasses RLS.
do $$
declare t text;
begin
  foreach t in array array['items','topics','topic_items','snapshots','sources',
                           'explainers','breakouts','verdict_reviews','job_runs']
  loop
    execute format('alter table %I enable row level security', t);
    execute format('drop policy if exists "public read" on %I', t);
    execute format('create policy "public read" on %I for select to anon, authenticated using (true)', t);
  end loop;
end $$;

-- Topics on only one source stay hidden from the app (spec: hard rules).
drop policy if exists "public read" on topics;
create policy "public read" on topics for select to anon, authenticated using (source_count >= 2);

-- The anon role needs table privileges as well as policies (new Supabase projects
-- can be created with "grant API access automatically" turned off).
grant usage on schema public to anon, authenticated;
grant select on all tables in schema public to anon, authenticated;
