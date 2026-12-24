# Admin Date Entry Implementation Plan (phase 1)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the admin add, edit, delete and approve units and timeline dates per admission cycle on the dashboard's Institutions page, so the public site launches with real, sourced dates.

**Architecture:** Client components inside the existing `institution-card.tsx` write straight to Supabase with the signed-in admin's session (RLS policy `admin_all` already permits it; no migration). All validation and row-building lives in one pure, unit-tested module (`lib/timeline-form.ts`); components only render forms and call it.

**Tech Stack:** Next.js 16.5.3 (dashboard), React 19, @supabase/ssr browser client, Tailwind 4, lucide-react, vitest.

**Spec:** `docs/superpowers/specs/2026-12-24-public-webapp-design.md` (section "Phase 1 … date entry").

## Global Constraints
- Admin-entered and admin-approved events: `verification = 'admin_approved'`.
- Derived columns the dashboard must set on every insert/update of `timeline_events`: `unit_key = unit_id ?? 0`, `key_date = date ?? '1900-01-01'`.
- Set `updated_at = new Date().toISOString()` on every update (no DB trigger exists).
- Event types are exactly the keys of `EVENT_TYPE_LABELS` in `dashboard/lib/format.ts`.
- Unique keys: units `(cycle_id, code)` = `uq_unit_cycle_code`; events `(cycle_id, unit_key, event_type, key_date)` = `uq_timeline_event_key`. Postgres error code `23505` → Bangla duplicate message, never the raw error.
- UI text in Bangla, matching the existing card's style (zinc palette, `rounded-lg` buttons, text-xs). Touch targets ≥ 36px height in this admin UI.
- No migration, no change to the bot, no change to RLS.
- Writing test rows to the live Supabase database needs the user's OK in chat first.

## Review Focus
1. Editing an event's unit or date must recompute `unit_key` / `key_date`; a stale `key_date` breaks the unique key and the bot's matching. (Task 1 tests.)
2. Deleting a unit that events still use: the FK sets `unit_id` null but leaves `unit_key`, so the dashboard must refuse with a Bangla message listing how many events use it. (Task 2.)
3. `end_date` before `date` must be rejected; an empty `date` must be rejected (the public site needs a date). (Task 1 tests.)
4. A whitespace-only unit code or text field becomes null / is rejected, never saved as `"  "`. (Task 1 tests.)
5. Approving a bot event (`unverified` → `admin_approved`) must change only `verification` and `updated_at`. (Task 1 test on `approvePayload`.)

---

### Task 1: Pure form logic `lib/timeline-form.ts`

**Files:**
- Create: `dashboard/lib/timeline-form.ts`
- Test: `dashboard/lib/timeline-form.test.ts`

**Interfaces:**
- Produces:
  - `type EventForm = { event_type: string; unit_id: string; date: string; end_date: string; time_text: string; display_bn: string; document_id: string }` (all strings, as form inputs give them; `unit_id` / `document_id` are `""` for none)
  - `type EventRowInput = { cycle_id: number; unit_id: number | null; unit_key: number; event_type: string; date: string; end_date: string | null; time_text: string | null; display_bn: string | null; key_date: string; verification: "admin_approved"; document_id: number | null; updated_at: string }`
  - `buildEventRow(form: EventForm, cycleId: number, now: Date): { ok: true; row: EventRowInput } | { ok: false; error: string }`
  - `buildUnitRow(code: string, nameBn: string, cycleId: number, now: Date): { ok: true; row: { cycle_id: number; code: string; name_bn: string | null; updated_at: string } } | { ok: false; error: string }`
  - `approvePayload(now: Date): { verification: "admin_approved"; updated_at: string }`
  - `dbErrorMessage(error: { code?: string; message: string }, kind: "unit" | "event"): string`
  - `emptyEventForm(): EventForm` (event_type `"exam"`, everything else `""`)
  - `eventToForm(ev: TimelineEventRow): EventForm`

- [ ] **Step 1: Write the failing tests** in `dashboard/lib/timeline-form.test.ts` (import `describe, expect, it` from `"vitest"`):

```ts
const NOW = new Date("2026-12-24T10:00:00Z");
const base = { event_type: "exam", unit_id: "", date: "2027-01-17", end_date: "", time_text: "", display_bn: "", document_id: "" };

it("builds an all-units event with derived keys", () => {
  const r = buildEventRow(base, 7, NOW);
  expect(r).toEqual({ ok: true, row: { cycle_id: 7, unit_id: null, unit_key: 0, event_type: "exam",
    date: "2027-01-17", end_date: null, time_text: null, display_bn: null, key_date: "2027-01-17",
    verification: "admin_approved", document_id: null, updated_at: NOW.toISOString() } });
});
it("uses the unit id as unit_key and trims text", () => {
  const r = buildEventRow({ ...base, unit_id: "12", time_text: " সকাল ১০টা ", display_bn: "  ", document_id: "301" }, 7, NOW);
  expect(r.ok && r.row).toMatchObject({ unit_id: 12, unit_key: 12, time_text: "সকাল ১০টা", display_bn: null, document_id: 301 });
});
it("keeps a range", () => {
  const r = buildEventRow({ ...base, event_type: "application_start", date: "2026-12-10", end_date: "2027-01-10" }, 7, NOW);
  expect(r.ok && r.row.end_date).toBe("2027-01-10");
});
it("rejects a missing date", () => { expect(buildEventRow({ ...base, date: "" }, 7, NOW)).toEqual({ ok: false, error: "তারিখ দিন।" }); });
it("rejects an end date before the date", () => {
  expect(buildEventRow({ ...base, end_date: "2027-01-16" }, 7, NOW)).toEqual({ ok: false, error: "শেষ তারিখ শুরুর তারিখের আগে হতে পারে না।" });
});
it("rejects an unknown event type", () => { expect(buildEventRow({ ...base, event_type: "party" }, 7, NOW).ok).toBe(false); });
it("builds a unit and rejects a blank code", () => {
  expect(buildUnitRow(" A ", " বিজ্ঞান ", 7, NOW)).toEqual({ ok: true, row: { cycle_id: 7, code: "A", name_bn: "বিজ্ঞান", updated_at: NOW.toISOString() } });
  expect(buildUnitRow("  ", "", 7, NOW)).toEqual({ ok: false, error: "ইউনিট কোড দিন।" });
});
it("approve changes only verification and updated_at", () => {
  expect(approvePayload(NOW)).toEqual({ verification: "admin_approved", updated_at: NOW.toISOString() });
});
it("maps duplicate errors to Bangla", () => {
  expect(dbErrorMessage({ code: "23505", message: "dup" }, "event")).toBe("এই ইউনিট, ধরন ও তারিখের ইভেন্ট আগেই আছে।");
  expect(dbErrorMessage({ code: "23505", message: "dup" }, "unit")).toBe("এই কোডের ইউনিট আগেই আছে।");
  expect(dbErrorMessage({ message: "boom" }, "unit")).toBe("সংরক্ষণ ব্যর্থ: boom");
});
it("round-trips an event row into a form", () => {
  const ev = { id: 1, cycle_id: 7, unit_id: 12, unit_key: 12, event_type: "exam", date: "2027-01-17", end_date: null,
    time_text: null, display_bn: "A ইউনিট", key_date: "2027-01-17", verification: "unverified" as const, status: null,
    document_id: null, created_at: "", updated_at: "" };
  expect(eventToForm(ev)).toEqual({ ...base, unit_id: "12", display_bn: "A ইউনিট" });
});
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd dashboard && npx vitest run lib/timeline-form.test.ts`
Expected: FAIL (cannot resolve `./timeline-form`).

- [ ] **Step 3: Implement `dashboard/lib/timeline-form.ts`** with the Interfaces above. Valid event types come from `Object.keys(EVENT_TYPE_LABELS)`; unknown type error text `"ইভেন্টের ধরন বেছে নিন।"`. Dates are `YYYY-MM-DD` strings from `<input type="date">`, so string comparison is correct for the range check. `unit_id`/`document_id` parse with `Number()`; non-positive or NaN → `null`.

- [ ] **Step 4: Run tests**

Run: `cd dashboard && npx vitest run lib/timeline-form.test.ts && npx tsc --noEmit`
Expected: all tests PASS, tsc prints nothing.

- [ ] **Step 5: Commit**

```bash
git add dashboard/lib/timeline-form.ts dashboard/lib/timeline-form.test.ts
git commit -m "dashboard: pure form logic for units and timeline events"
```

---

### Task 2: Unit editor

**Files:**
- Create: `dashboard/app/(dashboard)/institutions/unit-editor.tsx`
- Modify: `dashboard/app/(dashboard)/institutions/institution-card.tsx` (replace the "ইউনিটসমূহ (Units — Read-only)" block)

**Interfaces:**
- Consumes: `buildUnitRow`, `dbErrorMessage` from Task 1; `UnitRow`, `TimelineEventRow` from `@/lib/db-types`.
- Produces: `export function UnitEditor({ cycleId, units, events }: { cycleId: number; units: UnitRow[]; events: TimelineEventRow[] })` ("use client").

Behaviour:
- Lists units as now (chips). Each chip has edit (pencil) and delete (trash) icon buttons with `aria-label` "ইউনিট <code> সম্পাদনা" / "ইউনিট <code> মুছুন".
- "+ ইউনিট যোগ করুন" opens an inline form: code (required, max 32), Bangla name (optional), "সংরক্ষণ" / "বাতিল".
- Insert → `supabase.from("units").insert(row)`; edit → `.update(row).eq("id", id)`; on success `router.refresh()`.
- Delete: count `events.filter(e => e.unit_id === id).length`; if > 0 show `"এই ইউনিটে <n>টি ইভেন্ট আছে — আগে সেগুলো সরান বা অন্য ইউনিটে নিন।"` and do not call the DB. Otherwise `window.confirm("ইউনিট <code> মুছবেন?")` then `.delete().eq("id", id)`.
- Errors via `dbErrorMessage(error, "unit")`, shown next to the form (`role="alert"`).

- [ ] **Step 1:** Write `unit-editor.tsx` and swap it into `institution-card.tsx` (pass `cycle.id`, `cycle.units`, `cycle.timeline_events`).
- [ ] **Step 2: Verify**

Run: `cd dashboard && npx tsc --noEmit && npm run lint && npm test`
Expected: tsc silent, lint `0 problems` (no output lines with warning/error), all vitest suites pass.

- [ ] **Step 3: Commit**

```bash
git add "dashboard/app/(dashboard)/institutions/unit-editor.tsx" "dashboard/app/(dashboard)/institutions/institution-card.tsx"
git commit -m "dashboard: add, edit and delete units per admission cycle"
```

---

### Task 3: Event editor (add / edit / delete / approve, notice picker)

**Files:**
- Create: `dashboard/app/(dashboard)/institutions/event-editor.tsx`
- Modify: `dashboard/app/(dashboard)/institutions/institution-card.tsx` (replace the "টাইমলাইন ইভেন্ট (… Read-only)" block; pass `institution.id` down to `CyclePanel`)

**Interfaces:**
- Consumes: `buildEventRow`, `approvePayload`, `dbErrorMessage`, `emptyEventForm`, `eventToForm`, `EventForm` (Task 1); `EVENT_TYPE_LABELS`, `formatDateBn`, `VERIFICATION_LABELS` (`@/lib/format`); `Badge`, `verificationTone`.
- Produces: `export function EventEditor({ cycleId, institutionId, units, events }: { cycleId: number; institutionId: number; units: UnitRow[]; events: TimelineEventRow[] })` ("use client").

Behaviour:
- Keeps the existing table (type, unit, date range + time, text + doc link, verification badge) and adds an actions column: edit, delete, and for `verification === "unverified"` an "অনুমোদন দিন" button.
- "+ ইভেন্ট যোগ করুন" and edit open one inline form (`EventForm` state): event type `<select>` from `EVENT_TYPE_LABELS`; unit `<select>` ("সব ইউনিট" = `""` plus each unit code — name); date and optional end date `<input type="date">`; time text; short Bangla text (`maxLength` 200); official notice `<select>`.
- Notice options are loaded once when the form first opens: `supabase.from("documents").select("id,title,published_at").eq("institution_id", institutionId).order("published_at", { ascending: false, nullsFirst: false }).limit(30)`; label `#<id> · <title truncated to 60> · <formatDateBn(published_at)>`; first option "নোটিশ নেই" = `""`. If loading fails show the options as empty plus the error; the form still saves.
- Save: `buildEventRow(form, cycleId, new Date())`; on `ok:false` show the error; insert or `.update(row).eq("id", id)`; errors via `dbErrorMessage(error, "event")`; on success close form + `router.refresh()`.
- Delete: `window.confirm("এই ইভেন্ট মুছবেন? পাবলিক সাইট থেকেও সরে যাবে।")` then `.delete().eq("id", id)`.
- Approve: `.update(approvePayload(new Date())).eq("id", id)`.
- One form open at a time; buttons disabled while saving.

- [ ] **Step 1:** Write `event-editor.tsx` and swap it into `institution-card.tsx`.
- [ ] **Step 2: Verify**

Run: `cd dashboard && npx tsc --noEmit && npm run lint && npm test`
Expected: tsc silent, lint 0 problems, all vitest suites pass.

- [ ] **Step 3: Commit**

```bash
git add "dashboard/app/(dashboard)/institutions/event-editor.tsx" "dashboard/app/(dashboard)/institutions/institution-card.tsx"
git commit -m "dashboard: add, edit, delete and approve timeline events with notice picker"
```

---

### Task 4: Browser check and docs

**Files:**
- Modify: `dashboard/README.md` (if it exists; else `README.md`) — one short "Entering dates" paragraph.

- [ ] **Step 1:** Ask the user in chat before writing to the live database. With their OK, on the running dev server (`preview_start`), on one institution's cycle: add unit `TEST`, add an exam event for it with a notice, edit its date, try a duplicate (expect the Bangla duplicate message), try deleting unit `TEST` while the event exists (expect the refusal), delete the event, delete the unit. Check the browser console and server log show no errors and the page shows Bangla messages only.
Expected: every step behaves as stated; afterwards no `TEST` unit or test event remains (confirm with a read-only count query).
- [ ] **Step 2:** Check the Institutions page at 375 px width: forms usable, no horizontal page scroll (the table may scroll inside its own box).
- [ ] **Step 3:** Write the README paragraph (what the forms do, that admin dates go public, the duplicate rule).
- [ ] **Step 4: Commit**

```bash
git add dashboard/README.md
git commit -m "docs: how to enter admission dates in the dashboard"
```

## Final checks (after Task 4)
Run: `cd dashboard && npx tsc --noEmit && npm run lint && npm test` and `cd .. && uv run pytest -q && uv run ruff check .`
Expected: all green; pytest count unchanged from before this plan (393 passed).
