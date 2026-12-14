-- Reliable scheduling: Supabase pg_cron fires the GitHub workflows through workflow_dispatch,
-- because GitHub's own schedule drops many runs. Run with scripts/setup_cron.py (cron-setup.yml).
-- The GitHub token lives in Supabase Vault as 'github_dispatch_token'.
create extension if not exists pg_cron;
create extension if not exists pg_net;

create schema if not exists private;
revoke all on schema private from public, anon, authenticated;

create or replace function private.dispatch_workflow(workflow text) returns bigint
language plpgsql security definer set search_path = '' as $$
declare
  tok text;
begin
  select decrypted_secret into tok from vault.decrypted_secrets where name = 'github_dispatch_token';
  if tok is null then
    raise warning 'vault secret github_dispatch_token is missing';
    return null;
  end if;
  return net.http_post(
    url := 'https://api.github.com/repos/kanjali17/trend-radar/actions/workflows/' || workflow || '/dispatches',
    body := '{"ref": "main"}'::jsonb,
    headers := jsonb_build_object(
      'Authorization', 'Bearer ' || tok,
      'Accept', 'application/vnd.github+json',
      'X-GitHub-Api-Version', '2022-11-28',
      'User-Agent', 'trend-radar-cron'));
end $$;
revoke all on function private.dispatch_workflow(text) from public, anon, authenticated;

select cron.schedule('trends-dispatch', '*/10 * * * *', $$select private.dispatch_workflow('trends.yml')$$);
select cron.schedule('breakouts-dispatch', '40 * * * *', $$select private.dispatch_workflow('breakouts.yml')$$);
select cron.schedule('scorecard-dispatch', '30 6 * * 1', $$select private.dispatch_workflow('scorecard.yml')$$);
select cron.schedule('signal-dispatch', '35 11 * * *', $$select private.dispatch_workflow('signal.yml')$$);
