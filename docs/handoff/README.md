# Handoff: remaining bot-core work (for Antigravity or any coding agent)

Project: admission news Telegram bot (Python 3.12, uv, SQLAlchemy, pytest).
Branch: `bot-core`. Tasks 1–5 are done and reviewed. Task 6 is done except for round 2 below.
Spec: `docs/superpowers/specs/2026-12-22-admission-bot-design.md`
Plan: `docs/superpowers/plans/2026-12-22-bot-core.md`
Each `task-N.md` here = plan header (Global Constraints bind every task) + that task's full text.

## How to work (every step)
1. Read the task file, then the existing code it touches. Do not redesign earlier tasks.
2. TDD: write the failing tests named in the task, run `uv run pytest <file> -q` (see them fail), implement, run again.
3. Run `uv run pytest -q` (whole suite must pass) and `uv run ruff check .`.
4. One commit per step on `bot-core`, message `Task N: <what>`. Never push, never merge.
5. Append a short note to `docs/handoff/LOG.md`: task, commit hash, test count, anything you were unsure about.
6. No network in tests (use `respx` / fakes). Never put secrets in code; settings come from env via `config.py`.

Do the steps in this order. Stop after each one so Claude can check it.

## Step A: Task 6 round 2 (file: `src/admission_bot/analyze/analyst.py`, `analyze/llm.py`, `tests/test_analyst.py`, `tests/test_llm.py`)
Fix these, each with a test:
- **SEC20.** Links on tier-2 (news) docs: a link counts as verified only if its host is official for that institution (`is_official_host`) or it appears in the fetched official page. A link that is merely verbatim in the news text no longer counts. Compare whole URL tokens, not substrings (`http://a.com` must not match inside `http://a.com.evil`).
- **SEC21.** Before any host comparison, reject URLs containing a backslash, whitespace, control characters, or userinfo (`@` in the netloc). Keep the URL rebuilt from parsed parts.
- **SEC22.** `official_notice_url` goes through the same link checks as `links.*`.
- **SEC23.** In the bare-date evidence check, weekday names (Bangla and English), am/pm, and time words (e.g. টা, ঘটিকা, সকাল, বিকাল) count as date words. So "রবিবার ২৪ জানুয়ারি ২০২৭ সকাল ১০টা" is still bare-date.
- **SEC24.** In `llm.py`, add `class Deferred(QuotaExhausted)`. Raise it when some provider is exhausted and the rest failed only with `UnsupportedInput`. In `analyze()`, `Deferred` leaves that doc `fetched` and continues to the next doc. Plain `QuotaExhausted` still stops the loop.

## Step B: Task 7 (`task-7.md`)
No extra notes. Bangla text must be HTML-escaped (`text.html_escape`).

## Step C: Task 8 Editor (`task-8.md`). Important extra rules
The Analyst writes NO TimelineEvent/Unit rows (ruling R12). The Editor owns all of these:
- Create `Unit` and `TimelineEvent` rows from publishable extractions (`verification="official"`). Facts are in `Extraction.raw` (ExtractionResult JSON).
- The match key is (cycle, unit_key, event_type, key_date). The same key with the same values means a duplicate: no new post, and the doc is linked as `EventDocument`.
- An existing `unverified` event matched by an official fact is upgraded to `official`. Overwrite its non-key fields, and keep the old doc as an `EventDocument`.
- The same (cycle, unit, event_type) with a different date from a newer official notice means: update, `Change(status="applied")`, and a `date_change` post. If the existing event is `admin_approved`, or the new source is T2, it becomes `Change(status="pending")` and no auto post.
- Fee/eligibility/exam-pattern changes always become `Change(status="pending")`.
- Unpublishable facts can be stored as `verification="unverified"` events (public RLS hides them) or left only in the Extraction. Pick one and say which in LOG.md.
- Low priority means `status="scheduled"` with `scheduled_for=NULL` (ruling R5). The Reminder digest picks these up.
- Baseline docs (`Document.baseline=True`) create no posts.

## Step D: Task 9 Publisher (`task-9.md`)
It sends only posts with `status="scheduled"` and a non-null `scheduled_for <= now`, with a hard cap of `settings.posts_per_hour` (8) sent in the last hour. Admin buttons use callback data `ap:<id>`, `ed:<id>`, `rj:<id>`. Tests use `FakeTelegram`; no real Telegram calls.

## Step E: Task 10 Reminder (`task-10.md`)
Digest = posts with low priority and null `scheduled_for`, sent at `settings.digest_hour` (20, Asia/Dhaka). An unactioned approval re-alerts after 2 h and expires after the event date or 7 days. Nothing unapproved is ever auto-published.

## Step F: Task 11 runner + CLI (`task-11.md`)

## Step G: Task 12 workflow + docs (`task-12.md`)
Do steps 1–5 only. Steps 6–7 need the owner's Supabase/Telegram keys; leave them as TODO in README.

## Known leftovers (do NOT do unless asked; Claude handles them in the final pass)
- page_watch overflow lines are lost.
- `canonical_url` keeps `utm_*`.
- `text` stays with no `server_default`.
- Others are listed in `.superpowers/sdd/2026-12-22-bot-core/progress.md`.

## Step C-fix: Editor isolation (do this before Step D)
`edit()` commits once at the end, with no per-document isolation. One bad Extraction, for example `ExtractionResult.model_validate` failing or a render error, raises and aborts the whole run. Nothing gets committed, and every later run hits the same document again, so the Editor stalls forever.

Fix in `src/admission_bot/edit/editor.py`:
- Wrap each `_edit_one` call in `with session.begin_nested():`, then call `session.commit()` after each document.
- On any exception:
  - log it with `log.exception`;
  - roll back only that savepoint;
  - set `ex.edited_at = now` and `doc.status = "needs_review"`;
  - store a short error string in `Document.error`;
  - add `stats["errors"] += 1`;
  - continue with the next document.
- Test: two analyzed docs, where the first has invalid `Extraction.raw` (e.g. `{"foo": 1}`). The second still gets its post. The first ends `needs_review` with `edited_at` set. A second `edit()` call processes nothing new.

Fix these four issues from a security review in the same Step C-fix commit, each with a test:
1. **Auto-post needs a fact and clean text.** A post may be auto-scheduled only if it has at least one evidence-checked fact.
   - Route to `pending_approval` with reason `summary_unsafe` when `title_bn`, `summary_bn`, `display_bn` or `time_text` contains any of these: a URL or domain, an `@handle`, or a phone number (Bangla or ASCII digits, 10 or more in a row, `+880`/`01…` patterns).
   - For tier-2 docs that were T1-confirmed, render the auto-post without the model's `summary_bn` (pass `summary_bn=None`).
2. **Cycle link overwrite needs the same gate as dates.** In `_apply_cycle_fields`, auto-apply a link only when one of these holds:
   - the current value is empty, or
   - `doc.tier == 1`, the doc is newer (see item 4), `conflict_reasons` is empty, and the last applied Change for that field was not decided by an admin.

   In every other case record `Change(status="pending")` and leave the live value and `verified_at` untouched. Pass `conflict_reasons` into `_apply_cycle_fields`.
3. **admin_approved lock.** Before you choose `prior` (and before creating a new event, undated facts included), look up any `admin_approved` event with the same `cycle_id`, `unit_key` and `event_type`. If one exists with a different date, record a pending Change, add `admin_approved_conflict`, and do not create or update the event.
4. **Fail closed on recency.** `_is_newer_than` returns True only when both `published_at` values exist and the new one is strictly later. If either is missing, or they are equal, the order is unknown, and the result is a pending Change plus a `pending_approval` post with reason `recency_unknown`. Never use document id as the tiebreak.

## Step C-fix2: DONE by Claude (01fc29b) — skip
Fix all three in `src/admission_bot/edit/editor.py` and add a test for each.
1. In `_has_unsafe_text`, also check `fact.unit`.
2. Normalise text before the URL and phone checks:
   - apply `unicodedata.normalize("NFKC", s)`;
   - remove zero-width characters (U+200B–U+200D, U+2060, U+FEFF);
   - in the phone pattern, accept any run of 0–3 non-digit separators between digits, Unicode dashes included.

   Tests:
   - `০১৭১২​৩৪৫৬৭৮` (contains a zero-width space) is unsafe.
   - `example．com` (fullwidth dot) is unsafe.
3. When a link change is queued as pending in `_apply_cycle_fields`, add `link_conflict` to `conflict_reasons` so the post goes to `pending_approval`. The post must never auto-publish a link the profile rejected.


## Step H — Final review fixes
Read `docs/handoff/final-fixes.md` and do H1, H2, H3 in order (one commit each).


## Plan 2 — Dashboard (branch `dashboard`)
Read `docs/handoff/dashboard-plan.md` and do one step per request ("do Dashboard Step N only").


## Coverage expansion
Read `docs/handoff/coverage.md` and do one group per request ("do Coverage C1 only").
