# Plan 2 — Admin web dashboard + Telegram admin webhook

For Antigravity. Do the steps in order, **one step = one commit**, log each in `docs/handoff/LOG.md`, never push.
Authority: spec §11 "Admin interfaces" in `docs/superpowers/specs/2026-12-22-admission-bot-design.md`.
The Python bot is finished and must keep working: `uv run pytest -q` and `uv run ruff check .` stay green.

## Decisions (do not change)
- **Stack:** Next.js (App Router, TypeScript, strict) + `@supabase/ssr` + `@supabase/supabase-js`, Tailwind.
  Folder: `admission-bot/dashboard/`. Package manager: npm. Host: Vercel Hobby (owner deploys; you don't).
- **Auth:** Supabase Auth, email + password (`signInWithPassword`; no emails are sent — owner creates the user in Supabase and disables sign-ups). Only users whose `auth.uid()` is in `public.admins` get in.
  RLS already exists: `public.is_admin()` and an `admin_all` policy on every table (see `alembic/versions/0001_initial.py`).
- **Browser uses only the anon key + the user's session.** RLS does the authorization.
  `SUPABASE_SERVICE_KEY` and `TELEGRAM_BOT_TOKEN` are used ONLY in server code under `app/api/telegram/` and
  never imported by a client component. Never prefix them with `NEXT_PUBLIC_`.
- **Schema changes go through Alembic** in the Python repo (new file `alembic/versions/0003_admin_rpc.py`),
  not the Supabase SQL editor. The model drift test must still pass.
- **Approving never sends to Telegram from the dashboard.** It sets the post to `scheduled` with
  `scheduled_for = now()`; the Python Publisher sends it on its next run (single sender, so no double posts).
- Language: UI text Bangla-first, with short English labels where clearer. Mobile-friendly.
- Read column names from `src/admission_bot/db/models.py`. Don't guess them.

## Step 1 — DB functions (Python repo, Alembic 0003)
Create SQL functions, each `security definer`, `set search_path = public`, and each starting with
`if not public.is_admin() then raise exception 'forbidden'; end if;`. Revoke them from `anon` and grant execute to `authenticated`.
1. `admin_decide_post(p_id bigint, p_decision text, p_text text default null, p_actor text default null) returns text`
   - `p_decision` ∈ `approve` | `reject`. Only acts when the post's status is `pending_approval`. Otherwise return
     the current status without changing anything, which keeps old buttons and double clicks idempotent.
   - approve: if `p_text` is not null, set `text = p_text`; `status='scheduled'`, `scheduled_for=now()`,
     `decided_by=coalesce(p_actor,'dashboard')`; linked document `public = true`.
   - reject: `status='rejected'`, `decided_by=...`.
2. `admin_decide_change(p_id bigint, p_decision text, p_actor text default null) returns text`
   - Only for `status='pending'`. reject → `rejected`. approve → `approved` and write `new_value` into the target
     (`entity`/`entity_id`/`field`: `timeline_event` date/end_date/time_text/display_bn, or `admission_cycle` profile
     field). Read how `edit/editor.py` applies a Change and do the same in SQL. Unknown field → raise.
3. `admin_set_setting(p_key text, p_value jsonb)` upserts `settings` (used for `paused`).
Tests: a pytest that runs the migration on SQLite must skip the plpgsql part (wrap with `if dialect == 'postgresql'`).
Add a short docstring there that it was verified on Supabase by the owner.

## Step 2 — Next.js scaffold + auth
- `npx create-next-app@latest dashboard --ts --app --tailwind --eslint --no-src-dir --import-alias "@/*"`.
- `lib/supabase/{client,server,middleware}.ts` per the current `@supabase/ssr` docs (use Context7, don't guess).
- `middleware.ts`: every route except `/login` and `/auth/callback` needs a session. After login, call
  `select public.is_admin()`; if false, show "অনুমতি নেই" and sign out.
- `/login`: email + password → `signInWithPassword` (changed from magic link by the owner). `/auth/callback` stays for future use.
- `.env.example` in `dashboard/`: `NEXT_PUBLIC_SUPABASE_URL=`, `NEXT_PUBLIC_SUPABASE_ANON_KEY=`,
  `SUPABASE_SERVICE_KEY=`, `TELEGRAM_BOT_TOKEN=`, `TELEGRAM_ADMIN_USER_ID=`, `TELEGRAM_WEBHOOK_SECRET=`,
  `DASHBOARD_URL=`. No real values anywhere.
- README section: how the owner adds themselves:
  `insert into admins(user_id,email) select id,email from auth.users where email='<owner email>';`

## Step 3 — Pages (spec §11)
Layout: sidebar on desktop, bottom nav on mobile. Every list is paginated (50 rows) and newest first.
1. **Overview `/`**:
   - Today's counts: new documents, posts sent, pending approvals, errors.
   - Last run per worker with status badge (success, partial, failed) and the time since it ran.
   - Red banner if the last `publisher` run is older than 90 min ("বট চলছে না?") or if `paused` is true.
2. **Workers `/workers`**: `worker_runs` table (worker, started, duration, status, stats JSON pretty, errors).
   Filter by worker and status.
3. **Posts `/posts`**:
   - Tabs: pending_approval, scheduled, sending, posted, rejected, failed, expired.
   - Each row shows the text rendered as Telegram-safe HTML (escape everything except b, i, a, code) plus kind, priority, reason, and decided_by.
   - Pending posts get **Approve**, **Edit then approve** (textarea, max 4096 chars) and **Reject**, which call
     `admin_decide_post` with the actor `dashboard:<email>`.
   - Posted posts link to `https://t.me/<channel username>/<telegram_message_id>`. Get the channel username from the `NEXT_PUBLIC_CHANNEL_USERNAME` env.
4. **Changes `/changes`**: pending changes (entity, field, old → new, source document link). Approve or reject via
   `admin_decide_change`.
5. **Documents `/documents`**: list (title, source, tier, status, published_at, error). Detail page shows the text,
   the latest `extractions` row (AI output JSON, problems, confidence, publishable) and a link to the source URL.
   Add a "Retry" button for `needs_review` or `error` documents that sets `status='fetched', error=null, attempts=0`.
6. **Institutions & cycles `/institutions`**:
   - List institutions with their cycles.
   - Add a cycle (session text, active toggle).
   - Edit the cycle profile fields (the `*_bn` fields and URLs).
   - Show units and timeline events per cycle, read-only.
7. **Sources `/sources`**: name, URL, tier, enabled, last_success_at, fail_count. You can toggle `enabled` and change `tier` (1–3).
8. **Settings `/settings`**: Pause / Resume auto-post (`admin_set_setting('paused', true|false)`). It also shows the
   read-only thresholds from env (text only).

## Step 4 — Telegram admin webhook `app/api/telegram/route.ts`
- Runs on the Node runtime and uses the service key (server only).
- Reject the request with 401 unless the header `X-Telegram-Bot-Api-Secret-Token` equals `TELEGRAM_WEBHOOK_SECRET`.
- Ignore every update whose `from.id` is not `TELEGRAM_ADMIN_USER_ID`, but still return 200.
- Callback data `ap:<id>` / `rj:<id>`:
  - Call `admin_decide_post`. With the service key `is_admin()` is false, so instead add a second SQL
    function `bot_decide_post(...)` callable only by `service_role`, with the same body and no `is_admin` check.
  - `answerCallbackQuery` with the result ("অনুমোদিত, পরের রানে পোস্ট হবে" / "বাতিল" / "আগেই <status>").
  - Edit the admin message to remove its buttons.
- `ed:<id>`: answer with a link to `${DASHBOARD_URL}/posts?id=<id>` (edit happens in the dashboard).
- Commands:
  - `/pending`: up to 10 pending posts with their ids.
  - `/stats`: today's counts.
  - `/sources`: failing sources.
  - `/pause` and `/resume`: set the `paused` setting.
- No `/post` command in this plan.
- README: how the owner sets the webhook, using
  `curl "https://api.telegram.org/bot<TOKEN>/setWebhook" --data-urlencode "url=<DASHBOARD_URL>/api/telegram" --data-urlencode "secret_token=<SECRET>" --data-urlencode 'allowed_updates=["message","callback_query"]'`.
  Note that while the webhook is set, nothing else may call `getUpdates`.

## Step 5 — Checks and docs
- `npm run lint`, `npm run build` (typecheck) must pass. Add Vitest unit tests for the webhook:
  - a bad secret returns 401;
  - a non-admin user is ignored;
  - `ap:12` calls the RPC with id 12.
  Mock fetch and Supabase.
- `dashboard/README.md` (Bangla):
  - Vercel import with root directory `dashboard`;
  - env vars;
  - adding the owner to `admins`;
  - the Supabase Auth redirect URL `<DASHBOARD_URL>/auth/callback`;
  - setting the webhook.
- CI: add a `dashboard` job to `.github/workflows/ci.yml` (`npm ci`, `npm run lint`, `npm run build`, `npm test`),
  with `working-directory: dashboard`.

## Out of scope
The public website, a Bijoy converter, sending from the dashboard and new bot features.
