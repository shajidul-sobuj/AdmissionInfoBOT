# Handoff log


## Step A — Task 6 round 2 (SEC20–SEC24)
- **Commit:** `c5da0b8` (`Task 6: analyst round 2 (SEC20-SEC24)`)
- **Tests:** 235 passed (`uv run pytest -q`), `uv run ruff check .` clean.
- **Summary & notes:**
  - **SEC20:** Tier-2 link verification now checks only `is_official_host` and whole URL tokens extracted from the fetched official page (`official_text`), ignoring news `doc.text`/`doc.title`. Token comparison uses rebuilt URL keys (empty path normalized to `/`) rather than substring checks, and strips trailing prose punctuation/unmatched brackets. Also `_confirmed_by_official` now returns `(False, None)` on institution mismatch so wrong-institution pages cannot vouch for links.
  - **SEC21:** `_clean_url` rejects backslash, whitespace, control characters (`<0x20`, `0x7f..0x9f`), userinfo (`@` in netloc), bad ports, and non-http(s) schemes before any host comparison, and rebuilds valid URLs with `urlunsplit`. Both `_confirmed_by_official` (fetch target) and `_links_unverified` (mutating `result.official_notice_url` and `result.links.*` before `Extraction.raw` is saved) keep the rebuilt URL.
  - **SEC22:** `result.official_notice_url` now passes through the exact same `_links_unverified` check as `result.links.*`.
  - **SEC23:** `has_non_date_words` treats Bangla/English weekday names, ordinals, `am`/`pm` (including `a.m.`/`p.m.`), `o'clock`, and Bangla/English time words (e.g. টা, ঘটিকা, সকাল, বিকাল) as date words.
  - **SEC24:** Added `Deferred(QuotaExhausted)` in `llm.py`; `LLMRouter.extract` raises `Deferred` when some provider is exhausted and remaining providers failed only with `UnsupportedInput`. In `analyze()`, `Deferred` rolls back the doc (leaving it `fetched`), sets `stats["quota_exhausted"] = True`, and continues to the next doc, while plain `QuotaExhausted` still breaks the loop. (Flagged `quota_exhausted=True` on `Deferred` so existing `test_router_quota_plus_unsupported_pdf_waits_for_next_run` stays consistent and Task 11 can still report the run as `partial`.)

## Step B — Task 7 (Priority + post rendering)
- **Commit:** `236f36d` (`Task 7: priority classification and Bangla HTML post rendering`)
- **Tests:** 257 passed (`uv run pytest -q`), `uv run ruff check .` clean.
- **Summary & notes:**
  - Added `src/admission_bot/edit/priority.py` (`priority_for`): `category == "private"` always returns `"low"` (matching spec §10); `result`, `admit_card`, and `application_deadline` within 48 h (`0 <= days <= 2` for `date`, or `0 <= delta <= 48h` when both args are `datetime`) return `"urgent"`; `application_start`, `application_deadline` (>48 h / undated), `exam`, `merit_list`, `waiting_list`, `seat_plan`, `registration` return `"normal"`; `other` returns `"low"`.
  - Added `src/admission_bot/edit/compose.py` (`render_post`, `render_digest`, `render_reminder`): HTML-escapes all user/AI text via `text.html_escape`, validates/rebuilds `http(s)` links (and escapes `"` as `&quot;` in `href`), formats dates with `text.bn_date`, includes priority markers (`🔴 জরুরি` / `🟡` / `🟢`), source lines (`✅ সূত্র: অফিসিয়াল ওয়েবসাইট` / `📰 সূত্র: সংবাদমাধ্যম`), `#<SLUG upper>` + Bangla event tags, and `পুরনো → নতুন` on `date_change`.
  - Added optional `summary_bn: str | None = None` to `render_post` (so callers can pass a summary without changing the required signature) and enforced the 4096-char Telegram limit by truncating `summary_bn` first (pre-escape binary search so HTML tags/entities are never split), then long titles/trailing facts if still over budget.
  - Added `tests/test_priority.py` and `tests/test_compose.py`.

## Step C — Task 8 (Editor worker)
- **Commit:** `c200f6e` (`Task 8: editor worker`)
- **Tests:** 269 passed (`uv run pytest -q`), `uv run ruff check .` clean.
- **Summary & notes:**
  - Added `src/admission_bot/edit/editor.py` (`edit(session, settings, now) -> dict`) and `tests/test_editor.py` (12 tests covering all Task 8 and Step C extra rules).
  - **Unpublishable facts choice:** Left only in `Extraction.raw` (no `verification="unverified"` `TimelineEvent` or `Unit` rows are created from unpublishable extractions) so unverified/hallucinated facts cannot pollute `timeline_events`/`units`. Pre-existing `unverified` events are still upgraded to `official` on an exact-key match from a publishable extraction (overwriting non-key fields and keeping the old doc in `EventDocument`), and clean unpublishable/T2 extractions contradicting an existing `official`/`admin_approved` event still create `Change(status="pending")`. Extractions with `evidence_problems` skip fact matching/corroboration and go straight to `pending_approval`.
  - **Baseline handling:** Treats both `Document.baseline=True` (from Collector/Analyst) and `Source.baseline_done=False` as baseline: creates zero posts, still silently populates profiles/changes for clean T1 baseline docs, and sets `source.baseline_done=True` after processing.
  - **Date changes & conflicts:** Newer T1 official notice changing `(cycle, unit_key, event_type)` updates the existing `official` `TimelineEvent`, logs `Change(status="applied", decided_by="auto")`, keeps the old doc in `EventDocument`, and schedules a `date_change` post. Conflicts against `admin_approved`, any T2 source (even if T1-confirmed), or strictly older notices become `Change(status="pending")` + `pending_approval` (no auto post). Multiple dates for the same event type within the same document are treated as distinct events rather than a `date_change`.
  - **Priority / pause / profile changes:** Low priority creates `Post(status="scheduled", scheduled_for=None)` per R5. `AppSetting("paused")` blocks auto-publishing into `pending_approval(reason="paused")`. `fee_bn`, `eligibility_bn`, and `exam_pattern_bn` always queue `Change(status="pending")` and never auto-mutate `AdmissionCycle`.

## Step C-fix — Task 8 (Editor isolation & security hardening)
- **Commit:** `e5582bf` (`Task 8: editor isolation and security hardening`)
- **Tests:** 288 passed (`uv run pytest -q`), `uv run ruff check .` clean.
- **Summary & notes:**
  - **Per-document isolation:** Wrapped each `_edit_one` call in `with session.begin_nested():` and committed after each document. On any exception, rolls back only that savepoint, restores pre-doc `stats`, logs via `log.exception`, sets `ex.edited_at = now` and `doc.status = "needs_review"`, writes a truncated error to `Document.error`, increments `stats["errors"]`, commits, and continues.
  - **1. Auto-post fact & text hygiene:** Auto-scheduling requires at least one evidence-checked fact (`result.facts` non-empty, no `evidence_problems`). Any URL/domain, `@handle`, or phone number (10+ ASCII/Bangla digits, `+880`, or `01[3-9]...` patterns) in `title_bn`, `summary_bn`, `display_bn`, or `time_text` routes the post to `pending_approval` with reason `summary_unsafe`. T2 T1-confirmed auto-posts omit `summary_bn` (`summary_bn=None`).
  - **2. Cycle link overwrite gate:** `_apply_cycle_fields` takes `conflict_reasons`; non-empty cycle links are overwritten automatically only when `doc.tier == 1`, `conflict_reasons` is empty, the last applied `Change` for that field has `decided_by == "auto"`, and `_is_newer_than(doc, old_doc)` is True. Otherwise records `Change(status="pending")` and leaves the live link and `verified_at` untouched.
  - **3. `admin_approved` lock:** Before choosing `prior` or creating a new event (including undated facts), checks for any `admin_approved` `TimelineEvent` matching `(cycle_id, unit_key, event_type)`. If one exists with a different date, records `Change(status="pending")`, adds `admin_approved_conflict`, and neither creates nor updates any event.
  - **4. Fail closed on recency:** `_is_newer_than` returns `True` only when both `published_at` values exist and `doc.published_at > old_doc.published_at` (no `doc.id` tiebreak). Missing or equal timestamps record `Change(status="pending")` and route to `pending_approval` with reason `recency_unknown`.
  - Added tests in `tests/test_editor.py` covering isolation, savepoint rollback, and all 4 security items.

## Step D — Task 9 (Publisher worker + Telegram client)
- **Commit:** `05879c8` (`Task 9: publisher worker and Telegram client`)
- **Tests:** 319 passed (`uv run pytest -q`), `uv run ruff check .` clean.
- **Summary & notes:**
  - Added `src/admission_bot/publish/telegram.py` (`Telegram` protocol, `TelegramClient` wrapping `telegram.Bot` 22.8 with `ParseMode.HTML` and `LinkPreviewOptions(is_disabled=True)` via per-call `async with Bot(...)` inside `asyncio.run` to avoid closed-event-loop issues across calls, plus `FakeTelegram`).
  - Added `src/admission_bot/publish/publisher.py` (`publish(session, tg, settings, now, dry_run=False) -> dict`):
    - Normalizes `now` to UTC before SQL comparisons (`scheduled_for <= now_utc`, 1-hour window) so non-UTC aware datetimes compare accurately on SQLite as well as PostgreSQL.
    - Sends only `status="scheduled"`, `kind != "alert"`, non-null `scheduled_for <= now` posts to the channel (urgent first, then oldest `scheduled_for`), capped at `settings.posts_per_hour - posted_last_hour` (where `posted_last_hour` counts only channel posts with `telegram_message_id IS NOT NULL`, so absorbed digest sub-posts do not consume channel rate slots). Commits after each send so a later failure never double-posts an earlier item.
    - Sends `kind="alert"` posts to admin (`send_admin`), never the channel.
    - Notifies admin once for `status="pending_approval"` posts with `admin_message_id IS NULL`, appending escaped `reason` (capped within 4096 chars) and buttons `[("✅ Approve", "ap:<id>"), ("✏️ Edit", "ed:<id>"), ("❌ Reject", "rj:<id>")]`. On admin-send failure for a pending approval, keeps `status="pending_approval"` and `admin_message_id=None` so it retries notification rather than disappearing from the queue; channel/alert send errors mark `status="failed"` with token-redacted `error`.
    - `dry_run=True` prints to stdout with zero Telegram calls and zero DB status mutations.
  - Added `tests/test_publisher.py` (11 tests, all using `FakeTelegram` / stub `Bot`, zero network). (Note: Step C-fix2 was already committed at `01fc29b` before Step D.)

## Step E — Task 10 (Reminder worker)
- **Commit:** `431618e` (`Task 10: reminder worker (reminders, digest, expiry, re-alert)`)
- **Tests:** 326 passed (`uv run pytest -q`), `uv run ruff check .` clean.
- **Summary & notes:**
  - Added `src/admission_bot/remind/__init__.py`, `src/admission_bot/remind/reminder.py` (`remind(session, settings, now) -> dict`), and `tests/test_reminder.py` (6 tests).
  - **24 h reminders:** Schedules `kind="reminder"` posts for verified (`official` / `admin_approved`) `application_deadline`, `exam`, `admit_card`, and `result` events with `today <= date <= today + 1 day` (in `settings.tz`), deduplicated via `AppSetting("reminded:<event_id>")`.
  - **Daily digest:** Runs once per local day when `now_local.hour >= settings.digest_hour` (20, Asia/Dhaka), gated by `AppSetting("digest:<YYYY-MM-DD>")`. Combines `status="scheduled"`, `priority_level="low"`, `scheduled_for IS NULL` posts into one `kind="digest"` post scheduled for `now_utc`, marking absorbed posts `status="posted"`, `decided_by="digest"` (leaving `telegram_message_id=None` so they don't count against Publisher's hourly cap). Skips when empty and never touches `pending_approval`.
  - **Expiry (before re-alert):** Marks `pending_approval` posts as `expired` when `age >= settings.approval_expire_days` (7 d) or when their event date has passed (`< today`, checking `TimelineEvent.end_date or date`, and falling back to `Extraction.raw["facts"]` when `timeline_event_id` is None).
  - **Urgent re-alert:** For remaining `pending_approval` urgent posts older than `settings.approval_realert_hours` (2 h), creates one admin `kind="alert"` post tracked in `AppSetting("realerted:<post_id>")`. Never auto-publishes any unapproved post.

## Step F — Task 11 (Worker runner + CLI)
- **Commit:** `e78b3bc` (`Task 11: worker runner and Typer CLI`)
- **Tests:** 336 passed (`uv run pytest -q`), `uv run ruff check .` clean.
- **Summary & notes:**
  - Added `src/admission_bot/workers.py` (`run_worker`, `run_one`, `run_all`, `build_worker_fns`, `WORKER_NAMES`):
    - `run_worker` records start/finish/status (`success`, `partial` on `quota_exhausted` or failure counts `sources_failed`/`failed`/`errors`/`needs_review`, or `failed` on exception without re-raising), redacts secrets/bot tokens/DB passwords from `errors` and alert text, and queues at most one admin `kind="alert"` post per worker per 6 h (tracked in `AppSetting("worker_alert:<worker>")`) on `failed` or `partial` with `quota_exhausted` (skipped on `dry_run=True`).
    - `run_all` executes in order `collector`, `analyst`, `editor`, `reminder`, `publisher`. When `ADMISSION_BOT_FAKE=1` is set, injects `_RepeatingFakeProvider`, offline `MockTransport`, no-op fake collector, and `FakeTelegram` so end-to-end CLI tests make zero network calls.
  - Added `src/admission_bot/cli.py` (`admission-bot` Typer CLI): `init-db` (`alembic upgrade head`, clearing `get_settings`/`get_engine` caches so env overrides apply), `seed`, `run-all [--dry-run]`, `run <worker> [--dry-run]`, `loop [--interval 1800] [--dry-run] [--max-runs N]`, and `check-sources` (read-only fetch of enabled sources handling `insecure_tls`, prints link count or error, exits 1 if any fail).
  - Added `tests/test_workers.py` (5 tests) and `tests/test_cli.py` (4 tests); verified `uv run admission-bot --help`.

## Step G — Task 12 (Workflows, Bangla README, and extraction eval — steps 1–5)
- **Commit:** `f3e7b1e` (`Task 12: GitHub Actions workflows, Bangla README, and extraction eval`)
- **Tests:** 336 passed (`uv run pytest -q`), `uv run ruff check .` clean, YAML workflows validated.
- **Summary & notes:**
  - Added `.github/workflows/ci.yml` (`push`/`pull_request` → `uv sync --frozen --python 3.12`, `ruff check .`, `pytest -q`) and `.github/workflows/workers.yml` (`cron "*/30 * * * *"` + `workflow_dispatch` with optional `dry_run` input, `concurrency: group: workers`, `timeout-minutes: 10`, all secrets via GitHub Secrets).
  - Wrote Bangla-first `README.md` with owner setup steps (Telegram BotFather + test channel first, Gemini/Groq keys, Supabase DB + Storage, GitHub Secrets, 60-day GitHub Actions inactivity warning), CLI commands, hybrid approval rules, prominent warning that `ADMISSION_BOT_FAKE` must **never** be set in production, and explicit TODOs for Steps 6–7 (Supabase Postgres/RLS check and 2–3 day private test channel E2E).
  - Ran live `admission-bot check-sources` against a scratch SQLite DB: all 5 seeded sources returned `OK` (`nu.ac.bd`: 252 links, `dghs.gov.bd`: 1 link, `admission.eis.du.ac.bd`: 20 links, `prothomalo.com`: 1 link, `thedailystar.net`: 0 matching links). Collected 32 real notices into scratch DB (`sources_ok=5, sources_failed=0`) and hand-labeled 20 real notices (including 5 scanned PDFs: 3 pure image scans + 2 CamScanner watermark-only scans) in `docs/extraction-eval.md`.
  - **Real-world findings documented in `docs/extraction-eval.md`:** (1) CamScanner PDFs on `nu.ac.bd` have a 10-char `"CamScanner"` text layer, so Analyst currently treats them as text instead of `scanned=True`; (2) many `nu.ac.bd` PDFs use legacy Bijoy ANSI encoding (`SutonnyMJ`); (3) live Gemini dry-run/eval scoring remains TODO because `.env` / `GEMINI_API_KEY` was not configured.
  - **Security note:** `.env.example` had unstaged local edits containing real credentials and was deliberately NOT staged or committed.

## Step H — Final review fixes (H1, H2, H3)
- **Commits:**
  - **H1:** `a931ded` (`Step H1: prevent false date_change, duplicate fee re-posts, and superseded reminders`)
  - **H2:** `d0ee0d4` (`Step H2: reminder safety/date key, stale expiry, chat-unavailable alerts, at-most-once sending`)
  - **H3:** `f19fb37` (`Step H3: analyst retries, admin CLI, Supabase pooler, limits, page_watch, tracking params, stale runs`)
- **Tests:** 360 passed (`uv run pytest -q`), `uv run ruff check .` clean, YAML validated, SQLite migration `0002` CHECK constraint verified.
- **Summary & notes:**
  - **H1 (items 1–3):** Restricted date supersession (`prior` lookup + `date_change`) to `SINGLE_INSTANCE_EVENT_TYPES` (`application_start`, `application_deadline`, `admit_card`, `exam`) so multi-instance types (`merit_list`, `waiting_list`, `result`, etc.) create new events; required both `doc.tier == 1` and `old_doc.tier == 1` plus strict recency (else `pending_approval` with `date_change_review`). Fixed `all_duplicates` to never re-post regardless of `pending_profile` and counted `pending_added` only when a new pending `Change` is created. Skipped reminders when an event has a pending `date`/`end_date` `Change`.
  - **H2 (items 4–8):** Extracted the verbatim unsafe-text filter to `src/admission_bot/edit/safety.py` (re-exported from `editor.py`) and sanitized `render_reminder` (`display_bn` falls back to `EVENT_LABELS_BN[event_type]`, unsafe `time_text` dropped). Included event date in reminder key (`reminded:<id>:<YYYY-MM-DD>`). Expired stale due reminders (`event_date < today`) before sending/capping. Handled chat-level errors (`Forbidden`, `BadRequest` "chat not found", missing-config `RuntimeError`) as `channel_unavailable` (stays `scheduled`, breaks loop) and alerted in `run_worker` on `partial` runs with `channel_unavailable`, `failed`, `needs_review`, or `errors` > 0 (6h throttle). Added `sending` status via `alembic/versions/0002_post_sending.py` + `models.py` for at-most-once delivery and crash recovery.
  - **H3 (items 9–17):** Retried transient Analyst 5xx/timeout/network `AllProvidersFailed` and storage `httpx.HTTPError` up to 3 attempts before `needs_review`; truncated `summary_bn` to 400 chars in a Pydantic validator. Added `cycle add <slug> <session> [--activate]`, `pending`, `approve <post_id>`, `reject <post_id>` CLI commands. Disabled prepared statements (`prepare_threshold=None`) for Postgres in `make_engine`. Set `workers.yml` `timeout-minutes: 25`, Gemini client `HttpOptions(timeout=60_000)` (ms), and an 8-minute Collector deadline (`deadline_hit`). Fixed `page_watch` overflow lines on post-baseline runs to stay unseen for the next run, plus `> 15` line burst baseline + `"layout change?"` admin alert. Stripped `utm_*`, `fbclid`, `gclid` in `canonical_url`. Added `log.warning` + `strip_nul` on Collector source failures. Marked stale `WorkerRun` rows `running` > 30 min as `failed` at start of `run_all`. Updated `README.md` with Session pooler IPv4 vs IPv6 note, Actions 2,000-min budget note, First run guide, and stopgap admin CLI commands.

## Dashboard Step 1 — DB RPC functions (Alembic 0003)
- **Commit:** `0336ad2` (`Dashboard Step 1: Alembic 0003 admin RPC functions`) on branch `dashboard`
- **Tests:** 362 passed (`uv run pytest -q`), `uv run ruff check .` clean, model drift test (`test_migration_matches_models`) passes on SQLite.
- **Summary & notes:**
  - Created `alembic/versions/0003_admin_rpc.py` (revision `0003`, down_revision `0002`, PL/pgSQL executed only when `dialect == "postgresql"`, cleanly skipped on SQLite).
  - Implemented `public.admin_decide_post(bigint, text, text, text) returns text`, `public.admin_decide_change(bigint, text, text) returns text`, and `public.admin_set_setting(text, jsonb) returns void` — each `security definer`, `set search_path = public`, starting with `if not public.is_admin() then raise exception 'forbidden'; end if;`, revoked from `public, anon`, granted `execute` to `authenticated`.
  - Also included `public.bot_decide_post(bigint, text, text, text) returns text` (needed in Step 4 for the Telegram webhook using `service_role`, where `auth.uid()` is null): same body without `is_admin()`, revoked from `public, anon, authenticated`, granted `execute` ONLY to `service_role`.
  - **Important schema alignment (`admin_decide_change`):** Approving a pending `Change` sets `changes.status = 'applied'` (and returns `'applied'`) rather than `'approved'`, because `ck_change_status` in `models.py`/`0001_initial.py` enforces `status IN ('pending', 'applied', 'rejected')` and public RLS filters `status = 'applied'`. Also updates `timeline_events.key_date = coalesce(new_date, date '1900-01-01')` and `verification = 'admin_approved'`, preserves old `document_id` in `event_documents`, supports all `admission_cycles` profile/link columns + `entity='cycle'` activation, marks linked `documents.public = true`, and raises on unknown entity/field.
  - Added `test_migration_0003_admin_rpc_sql` in `tests/test_models.py` (with docstring noting Supabase owner verification).

## Dashboard Step 2 — Next.js scaffold + Supabase magic-link auth
- **Commit:** `37a8007` (`Dashboard Step 2: Next.js scaffold and Supabase magic-link auth`) on branch `dashboard`
- **Checks:**
  - `dashboard`: `npm run lint` clean (0 errors/warnings), `npm run build` passed (Next.js 16.5.3 Turbopack + TypeScript strict check, 7/7 static/PPR routes generated without `.env.local`).
  - Python bot: `uv run pytest -q` (362 passed), `uv run ruff check .` clean.
- **Summary & notes:**
  - Scaffolded `dashboard/` with `create-next-app@latest` (Next.js 16.5.3, React 19.3, TypeScript strict, Tailwind CSS v4, ESLint, App Router, `--no-src-dir`, `@/*` import alias) and installed `@supabase/ssr@^0.12.7` + `@supabase/supabase-js@^2.121.0`.
  - Added `dashboard/lib/supabase/{client,server,middleware}.ts` following `@supabase/ssr@0.12.7` (`getAll`/`setAll` with cache-control headers forwarded onto responses, `await cookies()` before env checks for Next.js 16 Cache Components compatibility, browser client using only `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY`).
  - **Next.js 16 note (`proxy.ts` vs `middleware.ts`):** Next.js 16 deprecated `middleware.ts` and renamed the file convention/export to `proxy.ts` (`export async function proxy(request)`), running on Node.js runtime (compatible with `cacheComponents: true`). Implemented `dashboard/proxy.ts` delegating to `dashboard/lib/supabase/middleware.ts` (`updateSession`), excluding `/api/telegram` and static assets.
  - Auth gate: every route except `/login`, `/auth/callback`, and `/api/telegram` requires an authenticated Supabase user (`supabase.auth.getUser()`) AND `supabase.rpc("is_admin") === true`. Non-admin authenticated users are signed out (clearing auth cookies on the redirect response) and redirected to `/login?error=unauthorized`, which renders `"অনুমতি নেই"`.
  - Implemented `/login` (`app/login/page.tsx` + `login-form.tsx` using `signInWithOtp` magic link), `/auth/callback` (handles PKCE `code` via `exchangeCodeForSession` and `token_hash`/`type` via `verifyOtp`, verifies `is_admin()`, signs out non-admins, guards `next` against open redirects via `lib/auth.ts`), `/auth/signout` (`POST`), and a minimal authenticated Bangla home page (`app/page.tsx`).
  - Added `dashboard/.env.example` (all required keys, empty values, no secrets, un-ignored via `!.env.example` in `dashboard/.gitignore`) and `dashboard/README.md` with local setup, Supabase Auth redirect URL instructions, and the owner `insert into admins(user_id,email) select id,email from auth.users where email='<owner email>';` SQL snippet.

## Dashboard Step 3 — Admin pages, responsive shell, and Telegram-safe HTML
- **Commit:** `d411466` (`Dashboard Step 3: Admin pages, layout, and Telegram-safe HTML`) on branch `dashboard`
- **Checks:**
  - `dashboard`: `npm run lint` clean (0 errors/warnings); `npm run build` passed (Next.js 16.5.3 Turbopack + TypeScript strict check, 15/15 routes built).
  - Security checks: verified zero imports/references to `SUPABASE_SERVICE_KEY` or `TELEGRAM_BOT_TOKEN` in dashboard app/components/lib; verified `sanitizeTelegramHtml` against XSS/script/javascript-href/img-onerror/unclosed-tag/pre-escaped-entity cases.
  - Python bot: `uv run pytest -q` (362 passed), `uv run ruff check .` clean.
- **Summary & notes:**
  - Added shared schema types (`lib/db-types.ts`, exact columns from `src/admission_bot/db/models.py`), Asia/Dhaka formatters (`lib/format.ts`), defense-in-depth `requireAdmin()` (`lib/supabase/require-admin.ts`), strict Telegram HTML sanitizer (`lib/telegram-html.ts` allowing only `b`, `i`, `a` with `http(s)` `href`, and `code`, escaping everything else and auto-closing unclosed tags), reusable 50-row paginator (`components/pagination.tsx`), and semantic badges (`components/status-badge.tsx`).
  - Added `(dashboard)/layout.tsx` + `components/dashboard-shell.tsx`: desktop sidebar + mobile bottom navigation bar (4 primary tabs + "আরও" drawer for the remaining 4 pages) keeping `/login` outside the shell. Removed the Step 2 placeholder `app/page.tsx`.
  - Implemented all 8 pages (all lists paginated at 50 rows, newest first, browser using only anon key + user session via RLS):
    1. **Overview `/`**: today's counts in Asia/Dhaka (new docs, sent posts, pending approvals, errors), last run per worker with status badge & time-ago, red banners for stale `publisher` (>90 min: `"বট চলছে না?"`) and `paused=true`.
    2. **Workers `/workers`**: `worker_runs` table (worker, started, duration, status, pretty `stats` JSON, `errors`) with worker and status filters.
    3. **Posts `/posts`**: tabs for all 7 `POST_STATUSES` with counts, Telegram-safe HTML rendering, kind/priority/reason/decided_by, **Approve**, **Edit then approve** (textarea max 4096 chars), and **Reject** calling `admin_decide_post` with `dashboard:<email>`, deep link support for `?id=<id>` (for Step 4 Telegram `ed:<id>`), and `https://t.me/<NEXT_PUBLIC_CHANNEL_USERNAME>/<telegram_message_id>` links on posted items.
    4. **Changes `/changes`**: pending changes (with status filter tabs), institution/cycle context, `old_value` → `new_value`, source document link, Approve/Reject via `admin_decide_change`.
    5. **Documents `/documents` & `/documents/[id]`**: filterable list (title, source, tier, status, published_at, error) and detail page with full text, latest `extractions` row (`raw` JSON, problems, confidence, publishable), safe source URL link, and **Retry** button for `needs_review`/`error` resetting `{ status: 'fetched', error: null, attempts: 0 }`.
    6. **Institutions & Cycles `/institutions`**: search + paginated list of institutions with cycles, inline **Add cycle** form (`session` + `active`), inline cycle profile editor (all `*_bn` fields + URLs + `active`/`status`), and read-only `units` and `timeline_events` tables per cycle.
    7. **Sources `/sources`**: name, safe URL link, kind, editable `enabled` toggle and `tier` (1–3) selector, `last_success_at`, `fail_count`, `last_error`.
    8. **Settings `/settings`**: Pause / Resume auto-post via `admin_set_setting('paused', true|false)` and read-only display of operational threshold env vars (text only, no secrets).

## Dashboard Step 4 — Telegram admin webhook (`app/api/telegram/route.ts`)
- **Commit:** `e4dd43a` (`Dashboard Step 4: Telegram admin webhook and README instructions`) on branch `dashboard`
- **Checks:**
  - `dashboard`: `npm run lint` clean (0 errors/warnings); `npm run build` passed (16/16 routes including `ƒ /api/telegram` on Node.js runtime; TypeScript strict check passed).
  - Secret scope check: verified `SUPABASE_SERVICE_KEY` and `TELEGRAM_BOT_TOKEN` are referenced strictly under `dashboard/app/api/telegram/` and nowhere else in app/components/lib/proxy.
  - Python bot: `uv run pytest -q` (362 passed), `uv run ruff check .` clean.
- **Summary & notes:**
  - Added `dashboard/app/api/telegram/route.ts` and `dashboard/app/api/telegram/telegram-api.ts` (runs on default Next.js 16 Node.js runtime; `export const runtime` omitted as required by `cacheComponents: true`).
  - Secret header check: compares `X-Telegram-Bot-Api-Secret-Token` against `TELEGRAM_WEBHOOK_SECRET` using `node:crypto` `timingSafeEqual`; returns HTTP `401` on missing/mismatched secret.
  - Admin gate: ignores any `callback_query` or `message` whose `from.id !== TELEGRAM_ADMIN_USER_ID` and returns HTTP `200` (`{ ok: true, ignored: true }`).
  - Callbacks:
    - `ap:<id>` / `rj:<id>` calls `supabase.rpc("bot_decide_post", { p_id, p_decision, p_text: null, p_actor: "telegram" })` (already created in Alembic `0003` for `service_role`), answers `answerCallbackQuery` with `"অনুমোদিত, পরের রানে পোস্ট হবে"` / `"বাতিল"` / `"আগেই <status>"`, and removes inline keyboard buttons via `editMessageReplyMarkup`.
    - `ed:<id>` answers the callback query and replies with a clickable `${DASHBOARD_URL}/posts?id=<id>` link.
  - Commands: `/pending` (up to 10 pending posts with ids + dashboard links), `/stats` (today's Asia/Dhaka counts + pause status), `/sources` (failing sources with `fail_count > 0`), `/pause` and `/resume` (upsert `settings` key `paused`). No `/post` command.
  - Updated `dashboard/README.md` with the exact `setWebhook` `curl` command and warning that nothing else may call `getUpdates` while the webhook is set.

## Dashboard Step 5 — Checks, Vitest webhook tests, Bangla README, and CI
- **Commit:** `4c18e06` (`Dashboard Step 5: Vitest webhook tests, Bangla README, and CI job`) on branch `dashboard`
- **Checks:**
  - `dashboard`: `npm run lint` clean (0 errors/warnings); `npm run build` passed (16/16 routes, TypeScript strict check passed); `npm test` passed (2 test files, 10 passed, 0 warnings).
  - CI YAML validated (`yaml.safe_load`: jobs `['lint-and-test', 'dashboard']`).
  - Python bot: `uv run pytest -q` (362 passed), `uv run ruff check .` clean.
- **Summary & notes:**
  - Installed `vitest@^5.1.2` and upgraded `@types/node` to `^22` (required by Vitest 5 peer dependency; keeps `npm ci` clean with zero peer-override flags) and added `"test": "vitest run"` + `dashboard/vitest.config.mts`.
  - Added `dashboard/app/api/telegram/route.test.ts` (7 tests, mocking `fetch` and `@supabase/supabase-js`): missing/wrong secret → 401, non-admin callback & message ignored with 200, `ap:12` calls `bot_decide_post` with `p_id: 12` + answers callback + removes inline buttons, `rj:12` + idempotent repeat click (`আগেই posted`), `ed:12` sends `${DASHBOARD_URL}/posts?id=12`, `/pause` & `/resume`, and `/pending`.
  - Added `dashboard/lib/telegram-html.test.ts` (3 tests) covering allowed tags (`b`, `i`, `code`, `http(s)` `a`), XSS/script/`javascript:`/`img onerror` escaping, preserved entities, and auto-closing unclosed tags.
  - Completed `dashboard/README.md` (Bangla): Vercel import with root directory `dashboard`, full env vars table (public vs server-only), adding owner to `admins` (user creation + SQL), Supabase Auth redirect URL `<DASHBOARD_URL>/auth/callback`, `setWebhook` `curl` command + `getUpdates` warning, and local check commands.
  - Added `dashboard` job to `.github/workflows/ci.yml` (`working-directory: dashboard`: Node 22, `npm ci`, `npm run lint`, `npm run build`, `npm test`).
