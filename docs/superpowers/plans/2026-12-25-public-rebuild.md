# Public Site Rebuild Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild `public-web` with the AIL brand and an eligibility-first home, plus every feature listed in the spec's Pages section.

**Architecture:** The cached Supabase reads, timeline rules and source links in `public-web/lib` stay. New pure modules (eligibility, own exams, exam time, home model, month grid, compare) carry the logic and have vitest tests; components only render them. Eligibility rules are drafted in the bot repo and written to the existing `admission_cycles.eligibility_rules` column by a dry-run-first CLI command.

**Tech Stack:** Next.js 16.5.3 (Cache Components), React 19.3.1, Tailwind 4.3.3, lucide-react, vitest 5; Python 3 / SQLAlchemy 2 / Typer / pytest for the CLI. No new dependency.

**Spec:** `docs/superpowers/specs/2026-12-25-public-rebuild-design.md`

## Old code to port
Source: `github.com/shajidul-sobuj/AdmissionInfoLagbeBOT` at `aec8f5d`, `web/static/`. Port and improve these; write new code only where the table has no entry. Old function names are in `app.js` unless noted.

| Task | Port from | Change while porting |
|---|---|---|
| 1 | `web/app/eligibility.py` rules | groups and conditions as in the table below |
| 2 | `evalRule`, `evalInst`, `ruleText`; `score` in `tools.js` | hundredths, "maybe" with a reason, stale guard |
| 3 | `parseMs`, `fmtTime`, `countdown`, `isMineUnit`, `myUnits` | Bangla/English times from `time_text` |
| 4 | `styles.css`, `applyTheme`, `renderNav`, `logo`, `emptyBox`, `toast`, `static/logos`, `logo.jpg` | contrast, 14 px minimum, class-based dark mode kept |
| 5 | `viewHome`, `ticket`, `toolGrid` | eligibility form in the hero |
| 6 | `viewUnis`, `filteredUnis`, `uniCards`, `openSearch`, `openSheet` | native dialog, shared matcher |
| 7 | `viewUni`, `eligBlock`, `changeRow` | sources on facts |
| 8 | `viewCalendar`, `monthGrid`, `eventCard`, `agenda` | list first, links instead of handlers |
| 9 | `viewMe`, `findClashes`, `deadlineEvent`, `shareCard`, `roundRect`, `fitText` | link safety, no glow |
| 10 | `openCompare`; `circulars` in `tools.js` | own pages |
| 11 | `photo`, `study` in `tools.js`; `viewUpdates` | keep the tested logic already in `public-web` |

## Global Constraints
- Execution: native (one session, one fresh reviewer at the end); the user asked to go ahead with the edit.
- The old look wins over the token table where they differ, as the spec's "Starting from the old code" says.
- Branch `public-rebuild`. No push, merge, deploy or live database write without the user's yes in chat.
- Before using a Next API, read its page in `public-web/node_modules/next/dist/docs/app/`.
- Anon key only; no write calls in `public-web`. GPA never appears in a URL or a request.
- Data functions keep `"use cache"` + `cacheLife({ stale: 60, revalidate: 300, expire: 3600 })`; "today" and "now" are read per request, never inside them.
- Colours, type scale (14, 16, 19, 24, 30, 38 px), 1040 px max width and bubble meanings exactly as in the spec's Visual design. Token names: `paper surface ink muted rule brand gold ok danger navy` (`navy` #0D3B61, white text, both themes). Focus ring: ink in light, gold in dark.
- Site name "Admission Info Lagbe?" everywhere, including titles ("<page> | Admission Info Lagbe?").
- Students are addressed as "তুমি" in all copy; existing "আপনি" text is converted.
- Bangla digits, Asia/Dhaka, touch targets at least 44 px, contrast at least 4.5:1, status never by colour alone, lucide icons, no emoji, no middle-dot meta strings (use separate lines or commas).
- External links only through `safeExternalUrl`, with `target="_blank" rel="noopener noreferrer"`.
- Error states keep `data-load-error="true"` (the service worker depends on it).
- Paths in Tasks 4 to 11 are relative to `public-web/`.
- Run from `public-web/`: `npm test`, `npm run lint`, `npm run build`. From the repo root: `uv run pytest -q`, `uv run ruff check .`.

## Review Focus
1. `eligibility_bn` edited by the bot after rules were written: the university must fall back to official text, not keep old results. Text that differs only in how "য়" is encoded must still match. (Tasks 1, 2)
2. GPA pairs whose float sum is off (4.10 + 3.90 against 8.00) must count as met. (Task 2)
3. A plan saved by the current site (no `units`, `secondTime`, `deadlines`) must load with its saved list intact; one bad new field must not erase the rest. (Task 3)
4. An exam time like "10:30 am / 03:30 pm", or none at all, must not show "NaN" in the countdown. (Task 3)
5. An own-deadline link of `javascript:` or free text must never become a clickable link. (Tasks 3, 9)

---

### Task 1: Eligibility rule file and import command

**Files:**
- Create: `src/admission_bot/registry/eligibility_2026_27.json`, `src/admission_bot/registry/eligibility.py`
- Modify: `src/admission_bot/cli.py` (command `import-eligibility`, same dry-run pattern as `import-catalog`)
- Test: `tests/test_eligibility.py`

**Interfaces:**
- Produces: `load_rules(path: Path = DEFAULT_RULES) -> dict[str, RuleSet]` (pydantic models `RuleSet{version: Literal[1], source_text: str, units: list[UnitRule], merit: Merit | None}`, `UnitRule{label, unit_codes, groups, other_groups: "no"|"maybe", total, total_hi, each, ssc, hsc, condition}`, `Merit{ssc, hsc, exam_max, source_text}`, extra fields forbidden); `plan_rules(session, rules) -> list[RuleRow]` with `RuleRow.status` in `write | same | text_differs | merit_text_differs | unknown_slug | unknown_unit_code`; `apply_rules(session, rules) -> list[RuleRow]` writes only `write` rows.
- JSON written to the column is the spec's shape exactly.

Text comparison: `unicodedata.normalize("NFC", s).strip()` on both sides.

Rule values to draft (S science, H humanities, B business, ANY all three; "o:no / o:maybe" is `other_groups`; numbers are total, `a-b` is total to total_hi, `e` each; c = condition, written in Bangla in the file). `source_text` is copied from the live column with a read-only query.

| slug | rules |
|---|---|
| du | A: S o:no 8.0 e3.5; B: H o:maybe 7.5 e3.0; C: B o:maybe 7.5 e3.0; E: ANY 6.5 |
| jnu | A: S o:no 8.0; B,D: H o:maybe 7.0-7.5; C: B o:maybe 7.0-7.5; E: ANY 6.5 |
| cu | A: S o:no 8.0; B,B1,B2: H o:maybe 7.0; C: B o:maybe 7.5; D,D1: H o:maybe 7.0 |
| ru | A: H o:maybe 7.0; B: B o:maybe 7.5; C: S o:no 8.0 c preliminary selection |
| ku | A,B: S o:no 8.0; C: H o:maybe 7.0; D: B o:maybe 7.0 |
| ju | no codes: none listed o:maybe 7.0-8.0 e3.5 c per-unit minimum 3.50 to 4.00 |
| sust | A: S o:no 8.0; B: ANY 7.0 |
| cou | A: S o:no 8.0; B,C: none listed o:maybe 6.5-7.0 |
| bup | FASS,FSSS,FBS: none listed o:maybe 8.0-9.0 |
| bmu | FEOS,FET: S o:no 7.5 e3.5; FMGP,FSA: ANY 7.0 e3.0 |
| hstu | no codes: none listed o:maybe 6.5-8.0 |
| dcu | no codes: S o:no 7.0; H o:maybe 6.0; B o:maybe 6.5 |
| gst | A: S o:no 7.5-8.0; B: H o:maybe 6.0; C: B o:maybe 6.5 |
| agri | S o:no 8.5 e4.0 c biology; merit 5, 5, 100 |
| medical | S o:no 8.5 c biology 3.50 and the SSC/HSC years; merit 8, 12, 100 |
| afmc | S o:no 8.5-9.0 c biology |
| nursing | BSc: S o:no 7.0; diploma: ANY 6.0 |
| buet | S o:no ssc 4.0 hsc 5.0 c pre-selection subjects |
| butex | S o:no e4.5 c 18.50 in four subjects |
| mist | B,C: S o:no ssc 4.0 c 18 to 19 in four subjects |
| aaub | S o:no e4.5 c maths and physics |
| kuet, ruet, cuet, iut | S o:no, no minimum, c subject grades / pre-selection as the text says |
| nu | S o:no ssc 3.5 hsc 3.0; H and B o:no ssc 3.0 hsc 3.0 |
| bou | ANY e2.5 c 2.50 to 3.50 by programme |

JU also has `merit` 1.5, 2.5, 80. Nursing has none. MIST codes are B and C in the database although the text says "Unit A / B": show this in the review.

- [ ] **Step 1: Write failing tests**: `test_every_shipped_rule_parses` (27 slugs; every slug in `seed.yaml`; `source_text` non-empty; each unit has a group or `other_groups == "maybe"`), `test_text_differs_is_not_written`, `test_nfc_variants_of_ya_match` (U+09DF against U+09AF U+09BC), `test_unknown_unit_code_is_reported_and_not_written`, `test_merit_text_differs_is_not_written`, `test_apply_writes_then_second_run_is_same`, `test_cli_dry_run_writes_nothing`.
- [ ] **Step 2: Run** `uv run pytest tests/test_eligibility.py -q`. Expected: FAIL, module not found.
- [ ] **Step 3: Implement** `eligibility.py`, the command `import-eligibility [--apply] [--table PATH]`, and the JSON. `--table` writes a Markdown review table: university, official text, then each rule in Bangla, plus a "যা ধরে নেওয়া হয়েছে" column naming each inference (`o:maybe`, sub-units B1, B2, D1).
- [ ] **Step 4: Run** the tests, full `uv run pytest -q`, `uv run ruff check .`. Expected: all pass.
- [ ] **Step 5: Dry run** against the live database: `uv run admission-bot import-eligibility --table docs/eligibility-review-2026-27.md`. Expected: "read-only transaction: on", 27 rows `write`, none differing. Fix the draft if not.
- [ ] **Step 6: Commit** "Add eligibility rules and a dry-run-first import command".

The live `--apply` is not part of this task. It waits for the user's review of the table.

### Task 2: Eligibility and merit logic for the site

**Files:**
- Create: `public-web/lib/eligibility.ts`, `public-web/lib/eligibility.test.ts`
- Modify: `public-web/lib/types.ts` (`PublicCycle.eligibility_rules: unknown`), `public-web/lib/data.ts` (`CYCLE_COLS`), `public-web/lib/merit.ts` + test

**Interfaces:**
```ts
export type Result = "yes" | "maybe" | "no" | "unknown";
export type Profile = { group: Group; ssc: number; hsc: number; secondTime: boolean };
export type UnitRule = { label: string; unit_codes: string[]; groups: Group[]; other_groups: "no" | "maybe";
  total: number | null; total_hi: number | null; each: number | null; ssc: number | null; hsc: number | null; condition: string | null };
export type Rules = { units: UnitRule[]; merit: { ssc: number; hsc: number; exam_max: number } | null };
export function parseRules(cycle: Pick<PublicCycle, "eligibility_rules" | "eligibility_bn" | "exam_pattern_bn">): Rules | null;
export function evaluateUnit(rule: UnitRule, p: Profile, secondTimeText: string | null): { result: Exclude<Result, "unknown">; why: string };
export function evaluateCycle(rules: Rules | null, p: Profile, secondTimeText: string | null): { result: Result; units: { rule: UnitRule; result: Exclude<Result, "unknown">; why: string }[] };
export function resultForCode(rules: Rules | null, code: string, p: Profile, secondTimeText: string | null): Result; // best rule naming the code, else "unknown"
export function officialMerit(m: NonNullable<Rules["merit"]>, ssc: number, hsc: number, exam: number): { gpa: number; gpaMax: number; total: number; max: number };
```

- [ ] **Step 1: Write failing tests** covering: group not listed with "no" and "maybe"; each of `total`, `each`, `ssc`, `hsc` missed gives "no"; total between `total` and `total_hi` is "maybe", at `total_hi` is "yes"; condition caps at "maybe" but a missed minimum still gives "no"; 4.10 + 3.90 meets 8.00; best unit wins; second-timer with text "নেই" gives "no", "আছে (৩ নম্বর কর্তন)" unchanged with the note in `why`, null gives "maybe"; `parseRules` returns null for version 2, wrong types, a group typo, or a changed `eligibility_bn`, accepts NFC variants, and drops only `merit` when `exam_pattern_bn` changed; `resultForCode` for CU "B1" and for DU "IBA" ("unknown"); medical 5.00/5.00/70 gives 100 + 70 = 170 of 200.
- [ ] **Step 2: Run** `npx vitest run lib/eligibility.test.ts`. Expected: FAIL.
- [ ] **Step 3: Implement.** Compare in hundredths (`Math.round(x * 100)`). `why` is one short Bangla sentence naming the first failed minimum, else the condition, else the second-time note, else "".
- [ ] **Step 4: Run** `npm test`. Expected: all pass, including the existing 106.
- [ ] **Step 5: Commit** "Evaluate eligibility rules in the browser".

### Task 3: Personal data, own exams and exam time

**Files:**
- Modify: `public-web/lib/plan.ts`, `public-web/lib/plan.test.ts`, `public-web/lib/use-saved.ts`, `public-web/lib/dates.ts`, `public-web/lib/dates.test.ts`, `public-web/lib/ics.ts` (only if own deadlines need it)
- Create: `public-web/lib/my-exams.ts`, `public-web/lib/my-exams.test.ts`

**Interfaces:**
```ts
export type OwnDeadline = { id: string; title: string; date: string; url: string | null };
export type PlanState = { v: 1; saved: string[]; group: Group | null; ssc: number | null; hsc: number | null;
  secondTime: boolean; units: Record<string, string[]>; deadlines: OwnDeadline[] };
export function profileOf(p: PlanState): Profile | null;            // null unless group, ssc and hsc are all set
export function cleanDeadline(i: { title: string; date: string; url: string }): OwnDeadline | { error: string };
// useSaved() adds: setUnits(slug, codes | null), setSecondTime(b), addDeadline(d), removeDeadline(id), wipe()
export function examStartMs(date: string, timeText: string | null): number | null;  // Dhaka; first time in the text
export function formatTimeBn(timeText: string | null): string | null;               // "11:00 am" -> "সকাল ১১:০০"; unparsed text returned as is
export type ExamInput = { slug: string; name: string; unitCode: string | null; unitName: string | null; date: string; time: string | null };
export function isMyExam(e: ExamInput, plan: PlanState, result: Result): boolean;
```

- [ ] **Step 1: Write failing tests**: an old stored plan loads with `saved` intact and new defaults; a bad `units` or `deadlines` value becomes its default while the rest stays; stored GPA below 1 becomes null, not a reset; `parseGpa` accepts "৪.৫০", "4,5", " 5 " and returns undefined for "0.99", "5.01", "4.5.1", "abc"; `cleanDeadline` rejects an empty title, over 80 characters, an impossible date ("2027-02-30"), and `javascript:` or schemeless links, and turns an empty link into null; `examStartMs("2026-12-26","11:00 am")` equals `Date.parse("2026-12-26T11:00:00+06:00")`, "10:30 am / 03:30 pm" uses 10:30, "12:15 pm" and "12:15 am" are right, null and "সকালে" give null; `isMyExam`: unsaved is false, saved with picked units only those, saved without picks everything except "no", an exam without a unit is kept.
- [ ] **Step 2: Run** `npx vitest run lib/plan.test.ts lib/dates.test.ts lib/my-exams.test.ts`. Expected: FAIL.
- [ ] **Step 3: Implement.** `wipe()` removes every `localStorage` key starting with `ail.` and fires both change events (`ail:plan-change`, `ail:syllabus-change`). `toggle` off also drops that slug's `units`.
- [ ] **Step 4: Run** `npm test`. Expected: all pass.
- [ ] **Step 5: Commit** "Extend the saved plan with units, second time and own deadlines".

### Task 4: Brand shell and shared pieces

**Files:**
- Modify: `app/globals.css`, `app/layout.tsx`, `app/manifest.ts`, `app/error.tsx`, `app/not-found.tsx`, `components/nav.tsx`, `components/empty-state.tsx`, `components/save-button.tsx`, `public/sw.js` (`VERSION = "v2"`)
- Create: `components/header.tsx`, `components/theme-toggle.tsx`, `components/bubble.tsx`, `components/uni-row.tsx`, `components/logo.tsx`, `lib/theme.ts`, `lib/theme.test.ts`, `public/brand/logo.jpg` (from the user's old repo `web/static/logo.jpg`)

**Interfaces:**
- `<Bubble result size?>` renders filled, half, empty, or nothing for unknown, with text "যোগ্য", "শর্ত আছে", "যোগ্য নয়" for screen readers.
- `<UniRow {slug, name, logo, result, note, right}>` is the bubble, logo, name, note, right-hand grid from the mockup, used on Home, ভার্সিটি and Compare picker.
- `THEME_KEY = "ail.theme"`, `themeScript: string` (inline head script: sets `class="dark"` from the stored value, else the system setting; try/catch), `<ThemeToggle>`.
- Fonts: `Anek_Bangla` (600, 700) as `--font-display`, `Hind_Siliguri` (400, 500, 600) as `--font-bn`. Noto and Tiro are removed.
- Nav: হোম `/`, ভার্সিটি `/universities`, ক্যালেন্ডার `/timeline`, আপডেট `/updates`, আমার `/plan`.

- [ ] **Step 1: Write failing tests**: `themeScript` run against a stub document gives dark for stored "dark", light for stored "light" on a dark system, system value when nothing is stored, and does not throw when `localStorage` throws. Contrast test: each text token on `paper` and `surface` is at least 4.5:1 in both themes, and the focus ring at least 3:1 (token values in `lib/theme.ts` are read by the test and must equal those in `globals.css`).
- [ ] **Step 2: Run** `npx vitest run lib/theme.test.ts`. Expected: FAIL.
- [ ] **Step 3: Implement.** The dark variant is class based (`@custom-variant dark`), replacing the media query. `<html suppressHydrationWarning>`. The logo keeps its white tile in both themes.
- [ ] **Step 4: Run** `npm test && npm run lint && npm run build`, then open `/` in the browser at 360 px and 1200 px in both themes. Expected: no console errors, no theme flash on reload, no horizontal scroll.
- [ ] **Step 5: Commit** "Bring the AIL brand, themes and header to the public site".

### Task 5: Home

**Files:**
- Create: `lib/home-model.ts`, `lib/home-model.test.ts`, `components/home/eligibility-form.tsx`, `components/home/results.tsx`, `components/home/home-view.tsx`
- Modify: `app/page.tsx`, `components/exam-countdown.tsx`

**Interfaces:**
```ts
export type HomeUni = { slug: string; name: string; logo: string | null; rules: Rules | null; secondTimeText: string | null;
  open: { end: string; applyUrl: string | null } | null };
export function buildHomeUnis(season: Season, today: string): HomeUni[];   // Season = the data type of getSeason()
export type HomeResult = HomeUni & { result: Result; units: number; why: string };
export function rankResults(unis: HomeUni[], p: Profile): { matches: HomeResult[]; unknown: HomeResult[]; no: HomeResult[]; yesCount: number; maybeCount: number };
```

- [ ] **Step 1: Write failing tests**: open means `selectApplying` returned a row for it, `end` is the nearest end; `matches` puts open ones first by `end`, then the rest by name; unknown and no are separate; counts match; a university with no rules is never in `matches`; no valid rules anywhere gives empty `matches` and `no`.
- [ ] **Step 2: Run** `npx vitest run lib/home-model.test.ts`. Expected: FAIL.
- [ ] **Step 3: Implement** the page. First visit: form beside the next exam from 760 px, stacked below; then the open applications by deadline. After submit: results replace that list and the profile is saved. Returning: profile line with "জিপিএ বদলাও", countdown of `isMyExam` exams (else overall), nearest own dates (saved deadlines and `deadlines`, at most 5), results. Both: this week's exams, latest 5 updates, tools. No valid rules at all: form hidden. The headline reads "<n>টিতে তুমি যোগ্য, <m>টিতে শর্ত আছে" in a polite live region. Unknown shows as "আরও <n>টির নিয়ম দেখে নাও", folded; no is folded. No match: the spec's text with NU and Open University links when their result is yes or maybe. Countdown ticks each second only while visible, shows days, hours, minutes, seconds when `examStartMs` is known, else days only; it is not a live region. Avoid the flash with a class set by the head script when a complete profile is stored.
- [ ] **Step 4: Run** `npm test && npm run build`; check in the browser: first visit, submit science 4.50/4.00, reload (returning view, no flash), change GPA, bad GPA "6", keyboard only, JavaScript off (list of open applications readable).
- [ ] **Step 5: Commit** "Put eligibility first on the home page".

The rules are not live yet. Browser checks from here on run against a local stub: a small script in the scratchpad that serves the live rows plus Task 1's JSON over the same REST paths. No test switch goes into product code.

### Task 6: Universities and search

**Files:**
- Modify: `app/universities/page.tsx`, `components/university-search.tsx`, `lib/stage.ts` + test
- Create: `lib/search.ts`, `lib/search.test.ts`, `components/search-dialog.tsx`

**Interfaces:**
- `matchUni(q: string, u: { name_bn: string; name_en: string | null; short: string | null; aliases: string[] }): boolean`, shared by the page and the dialog: NFC, lower case, trims, ignores spaces, dots and hyphens.
- `Stage.label` loses its middle dot: "আবেদন চলছে, শেষ ১০ জানু".
- `<SearchDialog items>`: native `<dialog>`, opened by the header button and `/` (not while typing in a field); lists universities and the pages; closes on Escape and on navigation, focus returns to the button.

- [ ] **Step 1: Write failing tests**: "k u", "KU", "খুবি" and an alias find KU; both encodings of "য়" match; "zzz" finds nothing; empty matches all; stage label text.
- [ ] **Step 2: Run** the two test files. Expected: FAIL.
- [ ] **Step 3: Implement.** Filters: category, আমি যোগ্য (yes or maybe; without a profile it links to the home form), আবেদন চলছে, সেভ করা. Rows use `UniRow` with stage and next date.
- [ ] **Step 4: Run** `npm test && npm run build`; browser check of filters, `/`, Escape, focus return at 360 px.
- [ ] **Step 5: Commit** "Restyle the university list and add site search".

### Task 7: University page

**Files:**
- Modify: `app/u/[slug]/page.tsx`
- Create: `lib/steps.ts`, `lib/steps.test.ts`, `components/uni/header-actions.tsx`, `components/uni/unit-list.tsx`

**Interfaces:**
- `buildSteps(rows: TimelineRow[], cycle: PublicCycle, today: string): Step[]` with exactly five steps in order (start, deadline, admit card, exam, result), `Step = { key; label; dates: string[]; state: "done" | "now" | "next" | "missing"; link: string | null; source: SourceLink | null }`.
- `<UnitList>` shows each database unit with exam date, time and its `Bubble`, then rules without a unit code; checkboxes to pick units appear once the university is saved (`setUnits`).

- [ ] **Step 1: Write failing tests**: five steps always; past start is done; an open deadline is "now"; no date is "missing"; several exam dates listed in order; a `javascript:` portal URL gives a null link.
- [ ] **Step 2: Run** `npx vitest run lib/steps.test.ts`. Expected: FAIL.
- [ ] **Step 3: Implement.** Actions: save, add to calendar (that university's future dates), share (`navigator.share`, else copy the link and say "লিংক কপি হয়েছে"), compare, official site. Every fact, change, notice and source from the current page stays. Eligibility without a profile links to `/#form`; without valid rules it shows the official text only.
- [ ] **Step 4: Run** `npm test && npm run build`; browser check `/u/ku`, `/u/cu` (B1, D1), `/u/just` (few facts), `/u/nope` (404).
- [ ] **Step 5: Commit** "Rebuild the university page with steps and own eligibility".

### Task 8: Calendar

**Files:**
- Create: `lib/month.ts`, `lib/month.test.ts`, `components/month-grid.tsx`
- Modify: `app/timeline/page.tsx`, `components/timeline-filters.tsx`, `components/timeline-list.tsx`, `components/saved-scope.tsx`

**Interfaces:**
- `monthGrid(ym: string): { iso: string; inMonth: boolean }[]` in whole weeks, Saturday first; `rowsByDay(rows: TimelineRow[]): Map<string, TimelineRow[]>` (a range counts on its first and last day); `parseMonth(v: string | undefined, today: string): string`.
- URL: `/timeline` is the list; `/timeline?view=month&m=2027-01&d=2027-01-10` the grid. Filters are kept in both.

- [ ] **Step 1: Write failing tests**: January 2027 starts with Saturday 26 December 2026; February 2027 length; year change; bad `m` ("2027-13", "x") falls back to today's month; range on two days.
- [ ] **Step 2: Run** `npx vitest run lib/month.test.ts`. Expected: FAIL.
- [ ] **Step 3: Implement.** The month view is links, so it works without JavaScript. Each day link's accessible name is the date and event count; dots differ by shape as well as colour, with a legend. The chosen day's rows are listed below. "শুধু সেভ করা" works in both views.
- [ ] **Step 4: Run** `npm test && npm run build`; browser check at 360 px in both views and with JavaScript off.
- [ ] **Step 5: Commit** "Add a month view beside the season list".

### Task 9: আমার

**Files:**
- Modify: `app/plan/page.tsx`, `components/plan-view.tsx` (split into `components/plan/*.tsx`: profile, saved-list, routine, clashes, fees, deadlines, export, wipe)
- Create: `lib/share-card.ts`, `lib/share-card.test.ts`

**Interfaces:**
- `shareLines(exams: ExamInput[]): { date: string; title: string; time: string }[]` (at most 10, then a last line "আরও <n>টি"); `drawShareCard(canvas: HTMLCanvasElement, lines): void`, 1080 by 1350, no GPA on it.
- `PlanEvent` gains `unitCode: string | null` and `time: string | null`.

- [ ] **Step 1: Write failing tests**: `shareLines` order and the 10 limit; clashes use only `isMyExam` exams.
- [ ] **Step 2: Run** the tests. Expected: FAIL.
- [ ] **Step 3: Implement.** Own deadlines appear in the routine and in `.ics` (`uid` `own-<id>@admission-info-lagbe`). The link is rendered only through `safeExternalUrl`. "আমার সব ডেটা মুছে ফেলো" asks in a dialog, then `wipe()`. The share image waits for `document.fonts.ready`, then uses `navigator.share` with a file when supported, else downloads a PNG.
- [ ] **Step 4: Run** `npm test && npm run build`; browser check: save three universities, pick units, add and delete a deadline, a clash, `.ics` content, share image, wipe, blocked `localStorage`.
- [ ] **Step 5: Commit** "Turn the plan page into a personal routine".

### Task 10: Compare and circulars

**Files:**
- Create: `app/compare/page.tsx`, `components/compare-picker.tsx`, `lib/compare.ts`, `lib/compare.test.ts`, `app/circulars/page.tsx`, `lib/circulars.ts`, `lib/circulars.test.ts`
- Modify: `lib/data.ts` (`getCirculars`), `app/sitemap.ts`

**Interfaces:**
- `compareRows(a: InstitutionDetail, b: InstitutionDetail, today: string): { label: string; a: string; b: string }[]`; a missing fact is "এখনো আসেনি".
- `getCirculars(page: number, inst: number | null, q: string): Promise<Loaded<{ items: (PublicDocument & { institution_id: number })[]; total: number }>>`, 30 per page; `cleanQuery(q)` trims, caps at 60 characters and escapes `%`, `_` and `\` for `ilike`.

- [ ] **Step 1: Write failing tests**: missing facts; the same slug twice shows the picker; unknown slug shows the picker with a message; `cleanQuery` cases; page "0", "-1", "abc" becomes 1.
- [ ] **Step 2: Run** the tests. Expected: FAIL.
- [ ] **Step 3: Implement.** The picker is a GET form. Circulars today has only 3 public notices in the database (430 older ones are not public), so the page also lists each university's official site and portal links, and its intro says older notices are on the official sites.
- [ ] **Step 4: Run** `npm test && npm run build`; browser check `/compare?a=ku&b=ru`, `/compare?a=ku&b=ku`, `/circulars?q=%25`, page 99.
- [ ] **Step 5: Commit** "Add compare and circular pages".

### Task 11: Tools, updates, about and copy

**Files:**
- Modify: `app/tools/page.tsx`, `components/tools/*.tsx`, `app/updates/page.tsx`, `app/sitemap.ts`, `README.md`, every file still containing "আপনি", "আপনার" or "ভর্তি তথ্য লাগবে"
- Create: `components/tools/official-merit.tsx`, `components/new-badge.tsx`, `lib/seen.ts`, `lib/seen.test.ts`, `lib/copy.test.ts`, `app/about/page.tsx`

**Interfaces:**
- `SEEN_KEY = "ail.updates.seen.v1"`; `isNew(ts: string | null, seen: string | null): boolean` (first ever visit: nothing is new; null `ts` is never new).

- [ ] **Step 1: Write failing tests** for `isNew`, and a copy test that scans `app/` and `components/` and fails on "আপনি", "আপনার", "ভর্তি তথ্য লাগবে" and " · ".
- [ ] **Step 2: Run** `npx vitest run lib/seen.test.ts lib/copy.test.ts`. Expected: FAIL.
- [ ] **Step 3: Implement.** Official merit lists only universities with a valid `merit`, shows the formula and links the official site; for medical it shows the second-time deduction text as a note and does not subtract. The seen time is stored on leaving the page, not on opening it. About uses the old site's text without the AI and Gemini key sentences, the Telegram channel link, and the old site's public contact address (read from its live footer).
- [ ] **Step 4: Run** `npm test && npm run lint && npm run build`; browser check each tool and `/about`.
- [ ] **Step 5: Commit** "Restyle tools and updates, add About, one voice across the site".

### Task 12: Whole-site check

- [ ] **Step 1:** Run every page at 360, 768 and 1200 px in both themes against the stub with rules, and again against the live data without rules. Expected: no console errors, no horizontal scroll, official text where rules are missing.
- [ ] **Step 2:** Keyboard-only pass of Home, search, university, আমার; JavaScript off for `/`, `/universities`, `/u/ku`, `/timeline`, `/updates`.
- [ ] **Step 3:** Offline: load `/` and `/u/ku` from the production build, stop the server, reload. Expected: last page shown.
- [ ] **Step 4:** `npm test && npm run lint && npm run build`, `uv run pytest -q`, `uv run ruff check .`, and the secret scanner over `public-web`. Expected: all clean.
- [ ] **Step 5:** Fix what was found, each with a failing test where there is behaviour, and commit.

## After the plan (each needs the user's yes)
1. The user reviews `docs/eligibility-review-2026-27.md`; corrections go into the JSON; then the live `import-eligibility --apply`.
2. Merge `public-rebuild` to `master` and push.
3. Vercel project for `public-web` (the user's own action), after step 1.
