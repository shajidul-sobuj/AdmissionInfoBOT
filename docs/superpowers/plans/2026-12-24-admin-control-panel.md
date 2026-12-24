# Admin Control Panel (Agents · Health · Activity) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the existing dashboard into one control panel: each bot worker shown as a named agent with its role, status and history; live health of every external service (AI, Telegram, channel, Supabase, cron); a single activity feed; and controls (agent on/off, pause, retry, optional "run now").

**Architecture:** The bot stays one Python program run by GitHub Actions. A new `health` worker runs first in every run and writes cheap service checks to a new `service_health` table; `run_all` skips agents switched off in `settings`. The dashboard (Next.js 16, Supabase RLS) only reads: `worker_runs`, `service_health`, and a new `activity_feed` view built from tables that already exist, so no worker has to write extra log rows. No AI/Telegram key ever goes to Vercel.

**Tech Stack:** Python 3 + SQLAlchemy 2 + Alembic + httpx + pytest (bot); Next.js 16 App Router + @supabase/ssr + Tailwind 4 + vitest (dashboard); Supabase Postgres.

**Spec:** the "Design" section below (agreed in chat 2026-12-24: one bot, agents by role in the web app, see activity, see what works/fails, which APIs and channel are live, maintain from one place).

## Design

| Agent (key) | Bangla name | Role shown in UI |
|---|---|---|
| `health` | স্বাস্থ্য পরীক্ষক | Checks AI, Telegram, channel, storage before each run |
| `collector` | সংগ্রাহক | Fetches notices from official sites |
| `analyst` | বিশ্লেষক | Reads notices with AI, extracts dates and facts |
| `editor` | সম্পাদক | Writes posts, decides auto vs approval |
| `reminder` | রিমাইন্ডার | Deadline reminders and nightly digest |
| `publisher` | প্রকাশক | Sends posts to the channel |
| `cleanup` | পরিচ্ছন্নতা | Deletes stored files no longer needed |

Pages (sidebar order): ওভারভিউ `/`, এজেন্ট `/agents`, এজেন্ট বিস্তারিত `/agents/[key]`, লাইভ স্ট্যাটাস `/health`, কার্যকলাপ `/activity`, then the existing Posts, Changes, Documents, Institutions, Sources, Settings. The old `/workers` page redirects to `/agents`.

Visual direction (ui-ux-pro-max, internal-tool profile, density 8, motion 3): App shell, dark-first neutral slate surfaces, 1px borders, semantic status colors, no decorative motion. Fira Code is Latin-only, so text uses **Noto Sans Bengali** (body + headings) with **Fira Code** only for numbers, ids and timestamps. SVG icons (lucide-react), never emoji as icons.

## Global Constraints

- Status vocabulary everywhere (DB, Python, TS): `ok | degraded | down | unknown`. Colors: ok `#22C55E`, degraded `#F59E0B`, down `#EF4444`, unknown `#94A3B8`. Always pair color with a text label and icon (never color alone).
- Agent on/off lives in `settings` under key `agent:<key>:enabled` with JSON value `true|false`; missing key means enabled. `health` cannot be switched off.
- Cron staleness: no `worker_runs` row started in the last **70 minutes** → cron shown `down`; 40–70 → `degraded`.
- Health checks must never spend AI generation quota: only model-metadata / list-models calls.
- Each health check has a **5 s** timeout; the whole `health` worker must finish in under **30 s**.
- No secret is stored in `service_health.detail`; errors pass through the existing `_safe_error` redaction.
- Only new dashboard env vars: `GITHUB_DISPATCH_TOKEN` (fine-grained, this repo only, Actions: write) and `GITHUB_REPO` (`owner/name`). Both optional; when unset the "Run now" button is hidden. Added to `dashboard/.env.example` with empty values. The token is set by the user in Vercel, never in chat or git.
- Every new table/view is readable only by `is_admin()`; anon gets nothing. Views use `security_invoker = true`.
- Bangla UI copy; English only in code identifiers. Min body text 14px, touch targets ≥ 44px, visible focus ring, `prefers-reduced-motion` respected.
- Ruff line length 110; `uv run ruff check .` and `uv run pytest -q` green; dashboard `npm run lint`, `npm test`, `npm run build` green.

## Review Focus

1. **Telegram channel check when the bot is not admin** (current state for `@Admission_Info_Lagbe`): `getChatMember` returns an error or `member` → channel must show `down` with "বট চ্যানেলের অ্যাডমিন নয়", not crash the run. Test in Task 2.
2. **Health worker failing must not block posting**: if every check raises, the other agents still run. Test in Task 3.
3. **Disabled publisher with scheduled posts**: posts stay `scheduled`, nothing is lost, and the agent card says "বন্ধ". Test in Task 3.
4. **Empty database / first deploy**: no `worker_runs`, no `service_health` rows → every card shows `unknown`, pages render without throwing. Test in Task 5.
5. **Analyst hit a real 429 after the health check said ok**: the provider row must flip to `degraded` with "কোটা শেষ" in the same run. Test in Task 4.

---

## File Structure

Bot (Python):
- Create `alembic/versions/0004_control_panel.py` — `service_health` table, `activity_feed` view, index, RLS.
- Modify `src/admission_bot/db/models.py` — `ServiceHealth` model.
- Create `src/admission_bot/maintain/health.py` — checks + `record_health`.
- Modify `src/admission_bot/workers.py` — `health` worker first, skip disabled agents.
- Modify `src/admission_bot/analyze/analyst.py` — record provider quota/overload.
- Tests: `tests/test_health.py`, `tests/test_workers.py`, `tests/test_analyst.py`, `tests/test_cli.py`.

Dashboard (TypeScript):
- Modify `dashboard/app/globals.css`, `dashboard/app/layout.tsx` — tokens + fonts.
- Modify `dashboard/components/dashboard-shell.tsx` — new nav, lucide icons.
- Create `dashboard/components/status-pill.tsx`.
- Create `dashboard/lib/agents.ts` — agent metadata + status derivation (pure).
- Create `dashboard/lib/agents.test.ts`.
- Modify `dashboard/lib/db-types.ts` — `ServiceHealthRow`, `ActivityRow`.
- Create `dashboard/app/(dashboard)/agents/page.tsx`, `agents/agent-card.tsx`, `agents/agent-toggle.tsx`, `agents/[key]/page.tsx`.
- Create `dashboard/app/(dashboard)/health/page.tsx`.
- Create `dashboard/app/(dashboard)/activity/page.tsx`.
- Modify `dashboard/app/(dashboard)/page.tsx` — overview.
- Replace `dashboard/app/(dashboard)/workers/page.tsx` with a redirect.
- Create `dashboard/lib/github-dispatch.ts`, `dashboard/lib/github-dispatch.test.ts`, `dashboard/app/(dashboard)/agents/run-now-button.tsx`, `dashboard/app/(dashboard)/agents/actions.ts`.

---

### Task 1: Database — `service_health`, `activity_feed`, model

**Files:**
- Create: `alembic/versions/0004_control_panel.py`
- Modify: `src/admission_bot/db/models.py`
- Test: `tests/test_health.py` (model part)

**Interfaces:**
- Produces: table `service_health(service text PK, status text CHECK in (ok,degraded,down,unknown), detail text null, latency_ms int null, checked_at timestamptz not null default now())`.
- Produces: view `activity_feed(at timestamptz, agent text, level text, title text, ref_type text, ref_id bigint)` with `security_invoker = true`, unioning:
  - `documents` (non-baseline) → agent `collector`, level `info`, title = document title, at = `created_at`;
  - `extractions` → agent `analyst`, level `info`, at = `created_at`;
  - `documents` with status `needs_review`/`error` → agent `analyst`, level `warn`/`error`, at = `updated_at`;
  - `posts` created → agent `editor`; `posts` with `posted_at` → agent `publisher`; posts `failed` → `publisher`, `error`;
  - `posts`/`changes` with `decided_by like 'dashboard:%' or = 'telegram'` → agent `admin`, at = `decided_at`;
  - `worker_runs` with status `failed` → that worker, level `error`, title = first error.
- Produces: index `ix_worker_runs_worker_started (worker, started_at desc)`.
- Produces: `RUN_STATUSES` gains `"skipped"`; migration drops and recreates `ck_run_status` with it (used by Task 3).
- Produces: RLS `enable row level security` on `service_health`; policy `select using (public.is_admin())`; `grant select on activity_feed to authenticated`.
- Produces: SQLAlchemy `ServiceHealth(service: str, status: str, detail: str|None, latency_ms: int|None, checked_at: datetime)`, `HEALTH_STATUSES = ("ok","degraded","down","unknown")`.

Before writing the view, read the real column names in `models.py` (`Document`, `Extraction`, `Post`, `Change`); use them exactly, and drop any union branch whose source column does not exist rather than inventing one.

- [ ] **Step 1: Write failing test** `test_service_health_model_roundtrip`: insert `ServiceHealth(service="telegram", status="ok", latency_ms=120)` into the sqlite test DB, read it back, assert fields; inserting status `"bad"` raises `IntegrityError`; a `WorkerRun(status="skipped")` commits.
- [ ] **Step 2: Run** `uv run pytest tests/test_health.py -q` → FAIL (no model).
- [ ] **Step 3: Add model + `HEALTH_STATUSES` CheckConstraint** using the existing `_in()` helper; write migration `0004` (upgrade creates table, view, index, RLS; downgrade drops view, index, table).
- [ ] **Step 4: Run** tests → PASS; `uv run ruff check .` clean.
- [ ] **Step 5: Commit** `git commit -m "DB: service_health table and activity_feed view"`.

Applying 0004 to Supabase (`admission-bot init-db`) happens in Task 10 with the user's approval.

### Task 2: Health checks

**Files:**
- Create: `src/admission_bot/maintain/health.py`
- Test: `tests/test_health.py`

**Interfaces:**
- Consumes: `ServiceHealth` (Task 1); `Settings` (`gemini_api_key`, `gemini_model`, `gemini_fallback_model`, `groq_api_key`, `telegram_bot_token`, `telegram_channel_id`, storage settings); `make_http_client`; `Storage`; `_safe_error`.
- Produces:
  - `@dataclass CheckResult(service: str, status: str, detail: str | None, latency_ms: int | None)`
  - `record_health(session: Session, service: str, status: str, detail: str | None = None, latency_ms: int | None = None, now: datetime | None = None) -> None` (upsert by `service`)
  - `run_health_checks(session: Session, settings: Settings, client: httpx.Client, storage: Storage, now: datetime) -> dict[str, Any]` returns `{"ok": n, "degraded": n, "down": n, "results": {service: status}}`.
- Services and rules (service keys are fixed strings used by the dashboard):
  - `gemini`, `gemini-lite`: GET model metadata for the configured model via REST `https://generativelanguage.googleapis.com/v1beta/models/{model}` with the key in the `x-goog-api-key` header (never in the URL). 200 → ok; 429 → degraded "কোটা শেষ"; 503 → degraded "সার্ভার ব্যস্ত"; 401/403/404 → down; no key → unknown "কী সেট নেই".
  - `groq`: GET `https://api.groq.com/openai/v1/models` bearer; same mapping.
  - `telegram`: `getMe` → ok with bot username in detail, else down.
  - `channel`: `getChatMember(chat_id=telegram_channel_id, user_id=<bot id from getMe>)`; status `administrator` with `can_post_messages` true (or `creator`) → ok, detail = channel id; `administrator` without post right → degraded "পোস্ট করার অনুমতি নেই"; anything else or API error → down "বট চ্যানেলের অ্যাডমিন নয়". Skipped (unknown) if `telegram` is down.
  - `database`: `select 1` timed → ok (it ran, so the DB is up).
  - `storage`: list the bucket with limit 1 → ok, error → down.
- Every check: 5 s timeout, measured latency, exceptions converted to `down` with `_safe_error` text. One failing check never stops the others.

Verify the Telegram `getChatMember` response shape and Gemini models endpoint with Context7 before coding.

- [ ] **Step 1: Write failing tests** (respx mocks):
  - `test_channel_not_admin_is_down`: getMe ok, getChatMember returns `{"ok":true,"result":{"status":"member"}}` → results `channel == "down"`, detail contains "অ্যাডমিন নয়"; `telegram == "ok"`.
  - `test_channel_admin_without_post_right_is_degraded`.
  - `test_gemini_429_is_degraded_and_key_not_in_detail`: assert the API key string never appears in any `ServiceHealth.detail`.
  - `test_missing_groq_key_is_unknown`.
  - `test_one_check_raising_does_not_stop_others`: storage raises → `storage == "down"`, `telegram` still recorded.
  - `test_record_health_upserts`: two calls, one row, latest status.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** `health.py`.
- [ ] **Step 4: Run** → PASS; ruff clean.
- [ ] **Step 5: Commit** `"Health: cheap checks for AI, Telegram, channel, DB, storage"`.

### Task 3: Workers — `health` first, agent on/off

**Files:**
- Modify: `src/admission_bot/workers.py`
- Test: `tests/test_workers.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: `run_health_checks` (Task 2).
- Produces: `WORKER_NAMES = ("health","collector","analyst","editor","reminder","publisher","cleanup")`; `agent_enabled(session: Session, name: str) -> bool` (reads `settings` key `agent:<name>:enabled`; missing → True; `health` always True).
- Behavior: `run_all` checks `agent_enabled` before each worker; a disabled worker gets a `WorkerRun` with `status="skipped"` and `stats={"disabled": True}` (`"skipped"` was added to `RUN_STATUSES` in Task 1). Skipped runs never queue worker alerts. Fake mode returns `{"fake": True}` for `health`.

- [ ] **Step 1: Write failing tests:**
  - `test_health_runs_first`: run order from `run_all` with stub fns equals `WORKER_NAMES`.
  - `test_disabled_publisher_is_skipped_and_posts_stay_scheduled`: set `agent:publisher:enabled=false`, a scheduled post exists → publisher fn not called, its run status `skipped`, post still `scheduled`.
  - `test_health_cannot_be_disabled`.
  - `test_failing_health_does_not_block_other_agents`: health fn raises → its run `failed`, collector still runs.
  - Update `tests/test_cli.py` expected list.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** full suite → PASS.
- [ ] **Step 5: Commit** `"Workers: health agent first; agents can be switched off"`.

### Task 4: Analyst reports real provider trouble

**Files:**
- Modify: `src/admission_bot/analyze/analyst.py` (and `analyze/llm.py` only if the router needs to expose the last error kind)
- Test: `tests/test_analyst.py`

**Interfaces:**
- Consumes: `record_health` (Task 2); `LLMRouter.exhausted_providers`.
- Behavior: at the end of `analyze`, for each name in `router.exhausted_providers` call `record_health(session, name, "degraded", "কোটা শেষ")`. Provider names already match health service keys (`gemini`, `gemini-lite`, `groq`).

- [ ] **Step 1: Failing test** `test_real_quota_marks_provider_degraded`: provider raises `QuotaExhausted` → `ServiceHealth("gemini").status == "degraded"`. And `test_call_cap_does_not_touch_health`.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `"Analyst: mark exhausted AI providers in service_health"`.

### Task 5: Dashboard foundation — tokens, shell, agent metadata

**Files:**
- Modify: `dashboard/app/globals.css`, `dashboard/app/layout.tsx`, `dashboard/components/dashboard-shell.tsx`, `dashboard/lib/db-types.ts`, `dashboard/package.json` (add `lucide-react`)
- Create: `dashboard/components/status-pill.tsx`, `dashboard/lib/agents.ts`, `dashboard/lib/agents.test.ts`

**Interfaces:**
- Produces (`lib/agents.ts`):
  - `type HealthStatus = "ok" | "degraded" | "down" | "unknown"`
  - `type AgentKey = "health"|"collector"|"analyst"|"editor"|"reminder"|"publisher"|"cleanup"`
  - `const AGENTS: { key: AgentKey; nameBn: string; roleBn: string; icon: LucideIcon }[]` (names/roles from the Design table)
  - `agentStatus(runs: WorkerRunRow[], enabled: boolean, now: Date): { status: HealthStatus | "off"; labelBn: string }` — off if disabled; unknown if no runs; down if last run `failed`; degraded if last run `partial` or last 3 runs contain a failure; else ok.
  - `cronStatus(lastStartedAt: string | null, now: Date): HealthStatus` (thresholds from Global Constraints).
  - `SERVICE_LABELS: Record<string, string>` (gemini → "Gemini (প্রধান AI)", gemini-lite → "Gemini Lite (ব্যাকআপ)", groq → "Groq (ব্যাকআপ)", telegram → "টেলিগ্রাম বট", channel → "চ্যানেল", database → "ডাটাবেস", storage → "ফাইল স্টোরেজ", cron → "স্বয়ংক্রিয় চালনা (cron)").
- Produces: `<StatusPill status labelBn />` — icon + text + color token; `role="status"`.
- Tokens in `globals.css` (`@theme`): `--color-bg #0F172A`, `--color-card #1B2336`, `--color-muted #272F42`, `--color-border #475569`, `--color-fg #F8FAFC`, `--color-fg-muted #94A3B8`, plus the four status colors; a light variant under `prefers-color-scheme: light` meeting 4.5:1. Fonts via `next/font/google`: `Noto_Sans_Bengali` (body) and `Fira_Code` (mono).

- [ ] **Step 1: Failing vitest** in `agents.test.ts`: `agentStatus([], true, now)` → unknown; last run failed → down; disabled → off; `cronStatus` at 39/41/71 minutes → ok/degraded/down; `cronStatus(null)` → down.
- [ ] **Step 2: Run** `npm test` → FAIL.
- [ ] **Step 3: Implement** lib, pill, tokens, fonts, new nav (Overview, Agents, Live status, Activity, Posts, Changes, Documents, Institutions, Sources, Settings) with lucide icons replacing glyphs; mobile bottom nav keeps 4 primary items (Overview, Agents, Posts, Activity).
- [ ] **Step 4: Run** `npm test && npm run lint && npm run build` → PASS.
- [ ] **Step 5: Commit** `"Dashboard: design tokens, Bangla font, agent metadata, new nav"`.

### Task 6: Agents pages

**Files:**
- Create: `dashboard/app/(dashboard)/agents/page.tsx`, `agent-card.tsx`, `agent-toggle.tsx`, `[key]/page.tsx`
- Replace: `dashboard/app/(dashboard)/workers/page.tsx` with `redirect("/agents")`

**Interfaces:**
- Consumes: `AGENTS`, `agentStatus`, `StatusPill` (Task 5); `requireAdmin`; RPC `admin_set_setting(p_key, p_value)`.
- `/agents`: grid of cards (1 col mobile, 2 tablet, 3 desktop). Card: icon, Bangla name, role line, StatusPill, "শেষ চলেছে <relative time>", today's key counts from the last run's `stats` (collector `new_documents`, analyst `analyzed`, editor `posts_scheduled + posts_pending`, publisher `channel_sent`, cleanup `deleted`, health `ok/down`), last error (one line, truncated), a 24h strip of up to 48 run squares colored by status (each with `title` tooltip and an sr-only text summary), and the on/off toggle (hidden for `health`). Card links to `/agents/[key]`.
- `/agents/[key]`: 404 for unknown key; header like the card; paginated table (existing `pagination.tsx`, 25/page) of runs: start, duration, status, stats as key:value chips, errors expanded.
- Toggle: client component, optimistic, calls `admin_set_setting("agent:<key>:enabled", bool)`, shows error inline on failure and reverts; confirm dialog before switching **publisher** off ("চ্যানেলে পোস্ট বন্ধ হবে").

- [ ] **Step 1:** Build pages; verify in the browser pane at 375px and 1440px against the local Supabase-backed dev server: cards render with real runs, unknown agent → 404, toggle flips the `settings` row and the card shows "বন্ধ".
- [ ] **Step 2:** `npm run lint && npm run build` → PASS.
- [ ] **Step 3: Commit** `"Dashboard: agents overview and agent detail pages"`.

### Task 7: Live status page

**Files:**
- Create: `dashboard/app/(dashboard)/health/page.tsx`

**Interfaces:**
- Consumes: `service_health` rows, latest `worker_runs.started_at` (for cron), `SERVICE_LABELS`, `cronStatus`, `StatusPill`.
- Layout: top banner = worst status across services ("সব ঠিক আছে" / "কিছু সমস্যা আছে" / "জরুরি সমস্যা"); grouped list: AI (gemini, gemini-lite, groq), Telegram (telegram, channel), Infrastructure (database, storage, cron). Each row: label, pill, detail text, latency in Fira Code, "চেক: <relative time>". A row whose `checked_at` is older than 70 min shows `unknown` "পুরনো তথ্য". Missing row → unknown "এখনো চেক হয়নি". Page uses `export const dynamic = "force-dynamic"`.

- [ ] **Step 1:** Build; verify in browser with real rows after one local `admission-bot run-once` and with an empty `service_health` (unknown everywhere, no crash).
- [ ] **Step 2:** lint + build → PASS.
- [ ] **Step 3: Commit** `"Dashboard: live service status page"`.

### Task 8: Activity feed

**Files:**
- Create: `dashboard/app/(dashboard)/activity/page.tsx`

**Interfaces:**
- Consumes: view `activity_feed`, `AGENTS`.
- Query params `agent` (any AgentKey or `admin`) and `level` (`info|warn|error`); invalid values ignored. Newest first, 50 per page, keyset pagination on `at` (`?before=<iso>`). Rows grouped by day headers ("আজ", "গতকাল", date). Each row: time (Fira Code), agent icon + name, level pill, title, link to the referenced post/document/change page when `ref_type` matches an existing route.

- [ ] **Step 1:** Build; verify filters and paging in browser.
- [ ] **Step 2:** lint + build → PASS.
- [ ] **Step 3: Commit** `"Dashboard: unified activity feed"`.

### Task 9: Overview + optional Run now

**Files:**
- Modify: `dashboard/app/(dashboard)/page.tsx`
- Create: `dashboard/lib/github-dispatch.ts`, `dashboard/lib/github-dispatch.test.ts`, `dashboard/app/(dashboard)/agents/actions.ts`, `dashboard/app/(dashboard)/agents/run-now-button.tsx`
- Modify: `dashboard/.env.example`

**Interfaces:**
- Overview: KPI strip (pending approvals, posts sent today, new notices today, failed runs 24h), health strip (one pill per service group, links to `/health`), compact agent row (7 mini cards linking to `/agents/[key]`), latest 10 activity rows (link to `/activity`). Pause toggle stays reachable from Settings and is mirrored here.
- `buildDispatchRequest(repo: string, token: string): { url: string; init: RequestInit }` → POST `https://api.github.com/repos/${repo}/actions/workflows/workers.yml/dispatches`, headers `Authorization: Bearer <token>`, `Accept: application/vnd.github+json`, `X-GitHub-Api-Version: 2022-11-28`, body `{"ref":"master","inputs":{"dry_run":"false"}}`. `repo` must match `^[\w.-]+/[\w.-]+$` or it throws.
- Server action `runNow()` in `actions.ts`: `requireAdmin()` first; if env missing return `{ ok: false, reason: "not_configured" }`; 204 → `{ ok: true }`; else `{ ok: false, reason: "github_<status>" }`. Rate limit: refuse if a `worker_runs` row started in the last 5 minutes ("এইমাত্র চলেছে, একটু পরে চেষ্টা করুন").
- `RunNowButton` rendered on `/agents` and overview only when both env vars are set (checked server-side; the token never reaches the client).

- [ ] **Step 1: Failing vitest:** request URL/headers/body exact; bad repo string throws; token absent from the serialized body.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4:** `npm test && npm run lint && npm run build` → PASS; overview verified in browser.
- [ ] **Step 5: Commit** `"Dashboard: overview control center and optional Run now"`.

### Task 10: Rollout (each step needs the user's explicit OK)

- [ ] Code review of the whole branch (code-reviewer agent) and a security review of migration 0004, the RLS policies, and `runNow`; fix findings.
- [ ] Apply migration 0004 to Supabase with `admission-bot init-db` — **ask first**. Verify: `service_health` exists, anon `select` on it and on `activity_feed` returns nothing, admin select works.
- [ ] Push to `master` — **ask first**. Trigger one workflow run; verify `health` row in `worker_runs` and 7 `service_health` rows (gemini, gemini-lite, groq, telegram, channel, database, storage); expect `channel = ok` for the test channel.
- [ ] Vercel redeploys from `master`; check `/agents`, `/health`, `/activity` live.
- [ ] Optional: user creates the fine-grained token and sets `GITHUB_DISPATCH_TOKEN` + `GITHUB_REPO` in Vercel; verify the button starts a run.

## Out of scope (noted, not built)

- Editing agent prompts or schedules from the web (schedule lives in `workers.yml`/cron).
- Realtime push (Supabase Realtime); pages refresh on navigation, which matches the 30-minute run cadence.
- Multiple admin roles/permissions; there is one admin.
