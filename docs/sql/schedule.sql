-- Starts the bot every 30 minutes: Supabase asks GitHub to run .github/workflows/workers.yml.
-- GitHub's own schedule is best-effort and often skips runs; the workflow's concurrency group stops overlaps.
--
-- Before running this: in Supabase, Integrations > Vault, add a secret named github_dispatch_token holding a
-- GitHub fine-grained token for this repository only, with the single permission "Actions: read and write".
-- Never paste the token into this file.
create extension if not exists pg_cron with schema pg_catalog;
create extension if not exists pg_net with schema extensions;

select cron.schedule(
  'start-admission-bot',
  '10,40 * * * *',
  $$
  select net.http_post(
    url := 'https://api.github.com/repos/shajidul-sobuj/AdmissionInfoBOT/actions/workflows/workers.yml/dispatches',
    headers := jsonb_build_object(
      'Authorization', 'Bearer ' || (select decrypted_secret from vault.decrypted_secrets where name = 'github_dispatch_token'),
      'Accept', 'application/vnd.github+json',
      'Content-Type', 'application/json',
      'User-Agent', 'admission-bot-schedule'
    ),
    body := '{"ref": "master"}'::jsonb
  )
  -- Without the token there is nothing to send.
  where exists (select 1 from vault.decrypted_secrets where name = 'github_dispatch_token');
  $$
);

-- Did it work? 204 = started; 401 = token wrong or expired; 403/404 = token lacks this repository or permission.
--   select created, status_code, left(content, 200) from net._http_response order by created desc limit 5;
-- Stop it:
--   select cron.unschedule('start-admission-bot');
