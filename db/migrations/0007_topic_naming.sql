-- LLM topic naming (jobs/llm_naming.py).
--   llm_named_at : set once the LLM has produced the name + one-liner, so topics are not re-named every run.
--   naming_tries : failed attempts; topics stop being retried after a couple of failures.
--   hidden       : the LLM judged the topic not to be AI/tech news for developers; hidden from the app.
alter table topics add column if not exists llm_named_at timestamptz;
alter table topics add column if not exists naming_tries smallint not null default 0;
alter table topics add column if not exists hidden boolean not null default false;

drop policy if exists "public read" on topics;
create policy "public read" on topics for select to anon, authenticated
  using (source_count >= 2 and not hidden);
