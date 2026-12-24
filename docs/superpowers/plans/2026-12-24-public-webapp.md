# Public Student Web App Implementation Plan (phase 2)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A public, Bangla-first Next.js site (`public-web/`) that shows the bot's verified admission data (universities, one season-long timeline, updates) plus a local-only personal plan and planning tools.

**Architecture:** New Next.js app beside `dashboard/`, same versions and Cache Components. Server components read Supabase with the **anon key only** inside `"use cache"` functions (`cacheLife` ≤ 10 min freshness), so traffic hits the cache, not the database, and RLS decides what is public. All date, status, source and plan rules live in small pure modules with vitest tests; pages only render them. Personal data stays in `localStorage`.

**Tech Stack:** Next.js 16.5.3, React 19.3.1, @supabase/supabase-js ^2.121.0 (no @supabase/ssr — no sessions), Tailwind 4.3.3 via @tailwindcss/turbopack, lucide-react, vitest ^5, next/font (Noto Sans Bengali, Tiro Bangla). Bot side: Alembic migration + pytest.

**Spec:** `docs/superpowers/specs/2026-12-24-public-webapp-design.md`

## Global Constraints
- Read `public-web/node_modules/next/dist/docs/` (same as `dashboard/AGENTS.md` says) before using any Next API; this Next version differs from training data.
- Anon key only: env `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, `NEXT_PUBLIC_SITE_URL`; list them in `public-web/.env.example`. No service key, no database URL, no write calls anywhere in `public-web/`.
- Every data function: `"use cache"` + `cacheLife({ stale: 60, revalidate: 300, expire: 3600 })`.
- Time zone Asia/Dhaka; "today" starts at Dhaka midnight. Bangla digits and Bangla month/weekday names in all visible dates.
- Per institution use the active cycle with the greatest `session` string.
- Source link order: event's public document URL → cycle `apply_url` (application_*/registration), `admit_url` (admit_card/seat_plan), `result_url` (result/merit_list/waiting_list) → institution `official_url` ("অফিসিয়াল সাইট") → admin_approved with none: text "সূত্র: অ্যাডমিন যাচাই করেছেন", no link. Every external link: `rel="noopener noreferrer"`, `target="_blank"`, only `http(s)` URLs (reuse the dashboard's `safeExternalUrl` logic).
- Eligibility filter and per-university merit formulas are not built in v1.
- Visual tokens (spec "Visual design"): ink `#14241D`, paper `#F6F8F5`, surface `#FFFFFF`, green `#0B6B4F`, red `#C8283A` (only "আজ"/"শেষ দিন"/errors), muted `#5B6B63`, rule `#DCE3DE`; dark: paper `#0F1714`, surface `#16211C`, ink `#E6EEE9`, green `#3FB48A`, red `#FF6B78`. Type scale 14/16/19/24/32/48 px, body line-height 1.6. Tiro Bangla only for timeline date numerals and the countdown number. Max content width 680 px, left aligned. Lists not cards (cards only on Tools). No emoji in UI, lucide icons. No all-caps labels.
- Mobile first at 360 px; touch targets ≥ 44 px; visible focus ring; `prefers-reduced-motion` respected; contrast ≥ 4.5:1 in both themes.
- Empty states say what is missing and link the Telegram channel `https://t.me/Admission_Info_Lagbe`.
- Migration 0006 is applied to Supabase only after the user approves in chat. Deploying to Vercel is the user's action.
- Event type labels: copy `EVENT_TYPE_LABELS` from `dashboard/lib/format.ts` unchanged.

## Review Focus
1. An event with `end_date` spanning today, one ending today, one with no end date dated today, and one in the past must get "চলছে", "শেষ দিন", "আজ", "শেষ" — computed in Dhaka time, also between 18:00 and 24:00 UTC (the next Dhaka day). (Task 2 tests.)
2. A `changes` row whose `old_value` is not an ISO date must render as text, never crash or show "Invalid Date". (Task 3 test.)
3. An event whose document is not public (null from the join) must fall back down the source order, never render an empty link. (Task 3 test.)
4. Corrupt or old-format `localStorage` must reset to defaults, not crash the page. (Task 7 test.)
5. Supabase unreachable: pages render the empty/error state with the channel link instead of a 500. (Task 4 test of the result wrapper; Task 10 browser check.)

---

### Task 1: Scaffold `public-web/` with tokens, fonts and navigation shell

**Files:**
- Create: `public-web/package.json` (scripts `dev`, `build`, `start`, `lint`, `test` = `vitest run`; versions above), `next.config.ts` (`cacheComponents: true`, same turbopack CSS rule as `dashboard/next.config.ts`), `tsconfig.json`, `eslint.config.mjs`, `vitest.config.mts` (copy from dashboard), `.env.example`, `.gitignore`, `app/layout.tsx`, `app/globals.css`, `components/nav.tsx`, `app/page.tsx` (placeholder heading only), `README.md`
- Modify: `.github/workflows/` only if a dashboard CI job exists to copy (else none)

**Interfaces:**
- Produces: CSS custom properties `--ink --paper --surface --green --red --muted --rule` (light + `@media (prefers-color-scheme: dark)`), Tailwind theme colours `ink paper surface brand danger muted rule`, font variables `--font-bn` (Noto Sans Bengali 400/600/700) and `--font-date` (Tiro Bangla 400); `export function Nav()` — bottom tab bar under 768 px, top bar above, items হোম `/`, টাইমলাইন `/timeline`, ভার্সিটি `/universities`, আমার প্ল্যান `/plan`, টুলস `/tools`; active item `aria-current="page"`.

- [ ] **Step 1:** Create the files; `npm install` in `public-web/`.
- [ ] **Step 2: Verify** — Run: `cd public-web && npx tsc --noEmit && npm run lint && npm run build`
  Expected: no type errors, lint clean, build succeeds (stop any running dev server first; a build beside a dev server crashed it before).
- [ ] **Step 3: Commit** — `git add public-web && git commit -m "public-web: scaffold app, tokens, fonts, navigation"`

---

### Task 2: Dhaka dates and event status `lib/dates.ts`

**Files:** Create `public-web/lib/dates.ts`; Test `public-web/lib/dates.test.ts`

**Interfaces:**
- Produces:
  - `dhakaToday(now: Date): string` → `"YYYY-MM-DD"` in Asia/Dhaka
  - `bnDigits(s: string | number): string`
  - `formatDayBn(iso: string): { day: string; month: string; weekday: string; full: string }` e.g. `"2027-01-10"` → `{ day: "১০", month: "জানু", weekday: "রবিবার", full: "১০ জানুয়ারি ২০২৭" }`
  - `type EventStatus = "running" | "last_day" | "today" | "upcoming" | "past"`
  - `eventStatus(date: string, endDate: string | null, today: string): EventStatus`
  - `STATUS_LABELS: Record<EventStatus, string>` = `{ running: "চলছে", last_day: "শেষ দিন", today: "আজ", upcoming: "আসন্ন", past: "শেষ" }`
  - `daysUntil(date: string, today: string): number`

- [ ] **Step 1: Write failing tests** covering: `dhakaToday(new Date("2026-12-24T18:30:00Z")) === "2026-12-25"` and `dhakaToday(new Date("2026-12-24T17:59:00Z")) === "2026-12-24"`; `eventStatus("2026-12-10","2027-01-10","2026-12-25") === "running"`; `eventStatus("2026-12-10","2026-12-25","2026-12-25") === "last_day"`; `eventStatus("2026-12-25",null,"2026-12-25") === "today"`; `eventStatus("2026-12-26",null,"2026-12-25") === "upcoming"`; `eventStatus("2026-12-01","2026-12-20","2026-12-25") === "past"`; `formatDayBn("2027-01-10")` as above (2027-01-10 is a Sunday); `bnDigits(2027) === "২০২৭"`; `daysUntil("2027-01-10","2026-12-25") === 16`.
- [ ] **Step 2:** Run `cd public-web && npx vitest run lib/dates.test.ts` — Expected: FAIL, module missing.
- [ ] **Step 3:** Implement with `Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Dhaka" })` for `dhakaToday`; Bangla month/weekday names as fixed arrays (do not rely on the runtime's `bn` locale data).
- [ ] **Step 4:** Run the test — Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "public-web: Dhaka dates and event status"`

---

### Task 3: Timeline building, change matching and source links `lib/timeline.ts`

**Files:** Create `public-web/lib/types.ts`, `public-web/lib/timeline.ts`; Test `public-web/lib/timeline.test.ts`

**Interfaces:**
- Consumes: `eventStatus`, `formatDayBn` (Task 2).
- Produces (`types.ts`): `PublicInstitution { id; slug; name_bn; name_en; short; category; aliases: string[]; official_url; logo_url }`, `PublicCycle { id; institution_id; session; active; apply_url; admit_url; result_url; application_fee_bn; eligibility_bn; exam_pattern_bn; negative_marking_bn; second_time_bn; exam_centers_bn; verified_at }`, `PublicUnit { id; cycle_id; code; name_bn }`, `PublicEvent { id; cycle_id; unit_id; event_type; date: string | null; end_date; time_text; display_bn; verification: "official" | "admin_approved"; document: { url: string; title: string | null } | null }`, `PublicChange { id; entity; entity_id; field; old_value; new_value; created_at }` (ids `number`, text `string | null`).
- Produces (`timeline.ts`):
  - `type SourceLink = { href: string; label: string } | { href: null; label: "সূত্র: অ্যাডমিন যাচাই করেছেন" }`
  - `sourceFor(ev: PublicEvent, cycle: PublicCycle, inst: PublicInstitution): SourceLink | null` — order from Global Constraints; labels "অফিসিয়াল নোটিশ", "আবেদনের লিংক", "প্রবেশপত্রের লিংক", "ফলাফলের লিংক", "অফিসিয়াল সাইট"; `null` only for an `official` event with no link at all.
  - `type TimelineRow = { event: PublicEvent; inst: PublicInstitution; cycle: PublicCycle; unit: PublicUnit | null; status: EventStatus; source: SourceLink | null; previousDate: { iso: string | null; text: string } | null }`
  - `type MonthGroup = { key: string /* "2027-01" */; label: string /* "জানুয়ারি ২০২৭" */; rows: TimelineRow[] }`
  - `buildTimeline(input: { institutions; cycles; units; events; changes }, today: string): { past: MonthGroup[]; upcoming: MonthGroup[] }` — drops undated events; keeps only each institution's newest active cycle; sorts by date then institution `name_bn`; a row is "past" when status is `past`; `previousDate` from the newest applied change with `entity = "timeline_event"`, matching `entity_id`, `field` in (`date`, `end_date`); `iso` set only when `old_value` matches `^\d{4}-\d{2}-\d{2}$`.

- [ ] **Step 1: Write failing tests** with a small fixture (2 institutions, one with two active cycles "2025-26" and "2026-27"; events: running range, past, undated, admin_approved without document or URLs, official with private document (document `null`) but `result_url`). Assert: undated and old-cycle events absent; order by date; past vs upcoming split; month labels; `sourceFor` returns `result_url` with "ফলাফলের লিংক" for the private-document result event and the admin text for the link-less admin event; a change with `old_value: "১৫ জানুয়ারি"` gives `previousDate = { iso: null, text: "১৫ জানুয়ারি" }`, and `old_value: "2027-01-15"` gives `iso: "2027-01-15"`.
- [ ] **Step 2:** Run `npx vitest run lib/timeline.test.ts` — Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run — Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "public-web: timeline building, change matching, source links"`

---

### Task 4: Data layer `lib/data.ts` (anon, cached)

**Files:** Create `public-web/lib/supabase.ts`, `public-web/lib/data.ts`; Test `public-web/lib/data.test.ts`

**Interfaces:**
- Consumes: types (Task 3).
- Produces:
  - `type Loaded<T> = { ok: true; data: T } | { ok: false }`
  - `settle<T>(p: PromiseLike<{ data: T | null; error: unknown }>): Promise<Loaded<T>>` — `ok:false` on error, null data or a thrown error (logged with `console.error`, never rethrown).
  - `getSeason(): Promise<Loaded<{ institutions; cycles; units; events; changes }>>` — one call per table; events select `id,cycle_id,unit_id,event_type,date,end_date,time_text,display_bn,verification,document:documents(url,title)`; changes filtered `status = applied`, newest 500.
  - `getInstitution(slug: string): Promise<Loaded<{ inst; cycles; units; events; changes; documents: { id; url; title; published_at }[] }>>` (documents: that institution's newest 20 public ones).
  - `getUpdates(): Promise<Loaded<{ documents; changes; posts: { text: string; posted_at: string }[] }>>` (posts via RPC `public_recent_posts`, Task 5; if the RPC is missing, `posts: []`, still `ok`).
  - Each getter: `"use cache"` + the `cacheLife` from Global Constraints. `supabase.ts` creates the client with `{ auth: { persistSession: false, autoRefreshToken: false } }`.

- [ ] **Step 1: Write failing tests** for `settle`: resolves `{ok:true,data}`; `{data:null,error:{}}` → `{ok:false}`; rejected promise → `{ok:false}`.
- [ ] **Step 2:** Run — Expected: FAIL.
- [ ] **Step 3:** Implement. Then a read-only live check as anon: a throwaway script (not committed) in the scratchpad calling the same selects with the anon key and printing row counts. Expected: no permission errors; `events`/`units` counts match what the admin entered; `documents` returns only public rows.
- [ ] **Step 4:** Run tests — Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "public-web: cached anon data layer"`

---

### Task 5: Migration 0006 `public_recent_posts()` (bot repo)

**Files:** Create `alembic/versions/0006_public_posts.py`; Modify `tests/test_models.py`

**Interfaces:**
- Produces: `public.public_recent_posts() returns table(text text, posted_at timestamptz)` — `language sql stable security definer set search_path = public`; rows from `posts` where `status = 'posted'` and `kind in ('new_notice','correction')`, newest `posted_at` first, limit 50. `revoke execute ... from public`; `grant execute ... to anon, authenticated`. Downgrade drops it.

- [ ] **Step 1: Write failing test** `test_migration_0006_public_recent_posts_sql` in the style of `test_migration_0005_admin_changes_page_sql`: the SQL contains `security definer`, `set search_path = public`, `status = 'posted'`, `kind in ('new_notice', 'correction')`, `limit 50`, the revoke and grant lines, and downgrade drops the function.
- [ ] **Step 2:** Run `uv run pytest tests/test_models.py -q -k 0006` — Expected: FAIL.
- [ ] **Step 3:** Implement the migration.
- [ ] **Step 4:** Run `uv run pytest -q && uv run ruff check .` — Expected: all pass.
- [ ] **Step 5: Commit** — `git commit -m "migration 0006: public_recent_posts for the public site"`
- [ ] **Step 6:** Ask the user before `uv run alembic upgrade head`. After approval, verify as anon: the function returns rows of only `text, posted_at`; calling `select * from posts` as anon still fails.

---

### Task 6: Timeline and Home pages

**Files:** Create `public-web/app/timeline/page.tsx`, `public-web/components/timeline-list.tsx` (server), `public-web/components/timeline-filters.tsx` (client), `public-web/components/past-toggle.tsx` (client), `public-web/components/empty-state.tsx`; Modify `public-web/app/page.tsx`

**Interfaces:**
- Consumes: `getSeason`, `buildTimeline`, `dhakaToday`, `STATUS_LABELS`, `formatDayBn`, `daysUntil`; `useSaved()` (Task 7) for the "শুধু সেভ করা" filter and Home countdown — if Task 7 is not done yet, build the filter as all-only and add saved filtering in Task 7.
- Produces: `EmptyState({ title, body }: { title: string; body: string })` with the channel link.

Behaviour: timeline row layout per spec sketch (Tiro Bangla day numeral column, month + weekday below, institution short name + event label + unit, status chip; red only for `today`/`last_day`); past groups collapsed behind "অতীত দেখুন (n)"; filters by event group (আবেদন = application_*/registration, প্রবেশপত্র = admit_card/seat_plan, পরীক্ষা = exam, ফলাফল = result/merit_list/waiting_list) and category, kept in the URL query (`?type=exam&cat=engineering`) so links are shareable; changed date shows old crossed out (`<del>`) before the new. Home: today's Bangla date, "আবেদন চলছে" list (status running/last_day, with days left), next 7 days, countdown to the next exam (saved first, else any), latest 5 updates; each block has its empty state.

- [ ] **Step 1:** Build; run `npx tsc --noEmit && npm run lint && npm test`. Expected: clean, tests pass.
- [ ] **Step 2:** Browser check on `npm run dev` at 360 px and desktop, light and dark: rows read correctly, filters update the URL, past toggle works by keyboard. Expected: no console errors.
- [ ] **Step 3: Commit** — `git commit -m "public-web: timeline and home pages"`

---

### Task 7: Saved items, My plan, `.ics` export

**Files:** Create `public-web/lib/plan.ts`, `public-web/lib/plan.test.ts`, `public-web/lib/ics.ts`, `public-web/lib/ics.test.ts`, `public-web/lib/use-saved.ts` (client hook), `public-web/components/save-button.tsx`, `public-web/app/plan/page.tsx`

**Interfaces:**
- Produces:
  - `type PlanState = { v: 1; saved: string[] /* institution slugs */; group: "science" | "humanities" | "business" | null; ssc: number | null; hsc: number | null }`
  - `parsePlan(raw: string | null): PlanState` — invalid JSON, wrong `v`, wrong types or GPA outside 0–5 → defaults `{ v:1, saved:[], group:null, ssc:null, hsc:null }`; drops non-string slugs.
  - `findClashes(rows: { slug: string; date: string; label: string }[]): { date: string; a: string; b: string; kind: "same_day" | "next_day" }[]` — only exams of different institutions.
  - `parseFeeTaka(text: string | null): number | null` — a single amount like `"১২০০ টাকা"` or `"1,200 Tk"` → 1200; text with two or more different amounts → null.
  - `buildIcs(rows: { uid: string; date: string; endDate: string | null; title: string; url: string | null }[], now: Date): string` — VCALENDAR with all-day VEVENTs (`DTSTART;VALUE=DATE`, `DTEND` = day after end/date), a `VALARM` `TRIGGER:-P1D`, CRLF line endings, text escaped (`\\`, `\;`, `\,`, newline → `\n`), `PRODID:-//Admission Info Lagbe//BN`.
  - `useSaved(): { plan: PlanState; toggle(slug: string): void; setProfile(p: Partial<PlanState>): void }` — key `ail.plan.v1`, reads after mount (no hydration mismatch).
  - `SaveButton({ slug, name }: { slug: string; name: string })` — star, `aria-pressed`, label "সেভ করুন" / "সেভ করা হয়েছে".

- [ ] **Step 1: Write failing tests** for `parsePlan` (garbage string, `{"v":2}`, GPA 6, valid), `findClashes` (same day, consecutive days, same institution ignored), `parseFeeTaka` (Bangla digits, comma, two amounts → null, null input), `buildIcs` (contains `DTSTART;VALUE=DATE:20270117`, `DTEND;VALUE=DATE:20270118`, `TRIGGER:-P1D`, escaped comma, lines joined by `\r\n`).
- [ ] **Step 2:** Run — Expected: FAIL.
- [ ] **Step 3:** Implement; `/plan` page: group + GPA form (stored only in the browser, said so on the page), saved universities with their next date, clash warnings, fee total ("মোট আবেদন ফি" — sums parsed fees, lists unparsed ones as text), "ফোনের ক্যালেন্ডারে যোগ করুন" downloading `admission-plan.ics`. Add the saved filter to the timeline and the saved countdown on Home.
- [ ] **Step 4:** Run tests, tsc, lint — Expected: all pass.
- [ ] **Step 5: Commit** — `git commit -m "public-web: saved items, my plan, calendar export"`

---

### Task 8: Universities list and university page

**Files:** Create `public-web/lib/stage.ts`, `public-web/lib/stage.test.ts`, `public-web/app/universities/page.tsx`, `public-web/components/university-search.tsx` (client), `public-web/app/u/[slug]/page.tsx`, `public-web/public/logos/*` (copy of `dashboard/public/logos`)

**Interfaces:**
- Consumes: `getSeason`, `getInstitution`, `buildTimeline`, `sourceFor`, `SaveButton`.
- Produces: `stageOf(rows: TimelineRow[] /* one institution */, today: string): { label: string; tone: "brand" | "danger" | "muted" }` — running application → "আবেদন চলছে · শেষ <date>" (danger if last day); else next upcoming → "<event label> <n> দিন পরে" ("আজ <label>" when 0, danger); else "তথ্য আসছে" (muted).
- `localLogo(url)` same rule as `dashboard/lib/logos.ts`.

Behaviour: list = rows (logo, name, short, stage), search over `name_bn`, `name_en`, `short`, `aliases` (case-insensitive, Bangla as typed), category filter, "শুধু সেভ করা", "আবেদন চলছে". University page: header (logo, names, save star, official site), steps strip আবেদন → প্রবেশপত্র → পরীক্ষা → ফলাফল (filled when an event of that group is past or running), units with their dates, cycle facts each with "যাচাই: <date>" and official site link or "এখনো আসেনি", official links, recent applied changes, public notices. `generateMetadata` with Bangla title/description; unknown slug → `notFound()`.

- [ ] **Step 1: Write failing tests** for `stageOf` (running, last day, upcoming in 18 days, today, nothing).
- [ ] **Step 2:** Run — Expected: FAIL.
- [ ] **Step 3:** Implement the module and pages.
- [ ] **Step 4:** Run tests, tsc, lint; browser check `/universities` search "খুবি" / "ku" and `/u/ku`. Expected: pass; page renders with empty states where data is missing.
- [ ] **Step 5: Commit** — `git commit -m "public-web: universities list and university pages"`

---

### Task 9: Tools page

**Files:** Create `public-web/lib/merit.ts`, `public-web/lib/merit.test.ts`, `public-web/lib/resize.ts`, `public-web/app/tools/page.tsx`, `public-web/components/tools/merit-helper.tsx`, `public-web/components/tools/photo-resizer.tsx`, `public-web/components/tools/focus-timer.tsx`, `public-web/components/tools/syllabus-checklist.tsx` (all client)

**Interfaces:**
- Produces: `meritScore(input: { ssc: number; hsc: number; sscWeight: number; hscWeight: number; exam: number | null }): number` — `ssc*sscWeight + hsc*hscWeight + (exam ?? 0)`, rounded to 2 decimals; throws `RangeError` for GPA outside 0–5 or negative weights. `fitToKb(canvas: HTMLCanvasElement, maxKb: number): Promise<Blob>` — JPEG quality search from 0.92 down to 0.3 until `size ≤ maxKb*1024`, else the smallest.

Behaviour: cards (the one place cards are used). Merit helper labelled "সাধারণ হিসাব — তোমার ভার্সিটির সার্কুলারের নিয়ম দেখে ওজন দাও"; no per-university formulas. Photo resizer: presets ছবি 300×300 ≤100 KB, স্বাক্ষর 300×80 ≤60 KB plus custom; everything in the browser ("ছবি কোথাও আপলোড হয় না"). Focus timer 25/5 with pause, sound off by default. Syllabus checklist: add/remove/check items, stored in `ail.syllabus.v1` (parse defensively like `parsePlan`).

- [ ] **Step 1: Write failing tests** for `meritScore` (normal, null exam, GPA 5.5 throws).
- [ ] **Step 2:** Run — Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run tests, tsc, lint; browser check: resize a sample image to ≤100 KB and download. Expected: file ≤ 100 KB, 300×300.
- [ ] **Step 5: Commit** — `git commit -m "public-web: planning tools"`

---

### Task 10: Updates page, SEO, PWA and error states

**Files:** Create `public-web/app/updates/page.tsx`, `public-web/app/sitemap.ts`, `public-web/app/robots.ts`, `public-web/app/manifest.ts`, `public-web/app/icon.png` (from the channel logo if the user provides one, else a generated green tile with "ভ"), `public-web/public/sw.js`, `public-web/components/sw-register.tsx`, `public-web/app/error.tsx`, `public-web/app/not-found.tsx`

Behaviour: Updates lists channel posts (plain text rendered safely — strip HTML tags, never `dangerouslySetInnerHTML`), public notices and applied changes, newest first, each with its link. Sitemap: `/`, `/timeline`, `/universities`, `/tools`, `/updates`, and every `/u/<slug>`, base `NEXT_PUBLIC_SITE_URL`. Manifest: Bangla name "ভর্তি তথ্য লাগবে", theme `#0B6B4F`, background `#F6F8F5`, display `standalone`. Service worker: network-first for pages with a cached fallback of the last successful copy; cache-first for `/_next/static` and `/logos`; nothing for Supabase or other origins. `error.tsx` uses `EmptyState` ("তথ্য আনতে সমস্যা হয়েছে, একটু পরে আবার চেষ্টা করুন").

- [ ] **Step 1:** Build; run `npx tsc --noEmit && npm run lint && npm test && npm run build`. Expected: all pass.
- [ ] **Step 2:** Browser checks: Updates renders; `/sitemap.xml` and `/manifest.webmanifest` valid; with `NEXT_PUBLIC_SUPABASE_URL` pointed at an unreachable host, pages show the error/empty state with the channel link (no 500); offline reload of a visited page shows the cached copy.
- [ ] **Step 3: Commit** — `git commit -m "public-web: updates, SEO, PWA, error states"`

---

### Task 11: Quality pass, docs and deploy guide

**Files:** Modify `public-web/README.md`, root `README.md` (one line pointing to it)

- [ ] **Step 1:** Accessibility and layout pass on every page at 360 px and 1280 px, light and dark: keyboard-only navigation, focus visible, headings in order, images have `alt`, contrast spot checks, no horizontal scroll. Fix what fails, with a test where the cause is in a `lib/` module.
- [ ] **Step 2:** README (technical-docs rules): what it is, prerequisites, setup/run/test commands (each run once), env vars pointing at `.env.example`, structure, how data flows (bot → Supabase → RLS → cached pages, ≤10 min), deploy steps for a new Vercel project with root directory `public-web` (user performs them).
- [ ] **Step 3: Commit** — `git commit -m "docs: public web app README and deploy guide"`

## Final checks
Run: `cd public-web && npx tsc --noEmit && npm run lint && npm test && npm run build`, `cd ../dashboard && npm test`, `cd .. && uv run pytest -q && uv run ruff check .`
Expected: all green; dashboard 59 tests and bot tests (393 + the new 0006 test) pass.
