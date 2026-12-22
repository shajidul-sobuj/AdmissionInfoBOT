> **From the plan header.** Its Global Constraints bind this task. The
> rest is context for the whole plan, not work for this task: your
> requirements are the Task 12 section after the line of dashes.

# Admission Bot Core (Workers) Implementation Plan

**Goal:** Python workers that collect admission notices, analyse and verify them with AI, keep institution profiles, write Bangla posts, and publish to a Telegram channel on a schedule.

**Architecture:** One package `admission_bot` with five batch workers (Collector, Analyst, Editor, Reminder, Publisher) connected through database queue states; each run is recorded in `worker_runs` and a failing worker does not stop the others. A GitHub Actions cron runs them every 30 minutes. The admin webhook + dashboard (Vercel) are a separate later plan; until then pending items are only announced to the admin by Telegram message.

**Tech Stack:** Python 3.12, uv, SQLAlchemy 2.1 + Alembic, psycopg 3, httpx (<0.29, required by python-telegram-bot), selectolax (lexbor backend), feedparser, pypdf, google-genai, groq, python-telegram-bot 22.x (`Bot` only), pydantic-settings, typer, pytest + respx.

**Spec:** `docs/superpowers/specs/2026-12-22-admission-bot-design.md` (§ numbers below refer to it).

## Global Constraints
- Free tiers only; every quota configurable (`llm_max_calls_per_run`, `posts_per_hour`=8).
- Posts/summaries in Bangla, HTML parse mode; timezone `Asia/Dhaka`; Bangla numerals in dates.
- Auto-publish only per §6.6 (T1 or T1-confirmed + evidence ok + validation ok + confidence ≥ 0.8 + not duplicate + not paused). Unapproved items are never auto-published.
- Fee / eligibility / exam pattern changes always `pending` (§6.7).
- First run of each source = silent baseline: store + analyse, create no posts (§6.11).
- Secrets only from env (`SecretStr`); never logged. `.env` gitignored.
- Tests run on SQLite (no local Postgres/Docker); models must stay portable (JSON→JSONB variant, no ARRAY).
- Use `selectolax.lexbor.LexborHTMLParser` (the old modest backend raises ImportError in selectolax ≥1.0).

## Review Focus
1. **Bangla digits/spellings in dates** (`২৪ জানুয়ারী ২০২৭`, `24-01-27`, `২৪শে জানুয়ারি`) — evidence check must accept them; a date not in the text must be rejected. → Task 5 tests.
2. **Same notice seen again / from a second source** — no second document, no second post; corroboration row added. → Tasks 3 and 6 tests.
3. **AI quota exhausted or provider error mid-run** — documents stay `fetched` (retried next run), run status `partial`, nothing lost. → Task 6 test.
4. **Source down / HTML changed (zero links)** — `fail_count` increments, other sources continue, alert queued at threshold 3. → Task 3 test.
5. **Channel flooding** — more than 8 due posts in an hour → only 8 sent, rest stay `scheduled`. → Task 9 test.

---

### Task 12: Deployment workflow + docs + real-world verification

**Files:**
- Create: `.github/workflows/workers.yml`, `.github/workflows/ci.yml`, `README.md` (Bangla-first setup guide), `docs/extraction-eval.md`

**Interfaces:** none new.

- [ ] **Step 1:** `ci.yml`: on push/PR → `uv sync`, `ruff check`, `pytest`.
- [ ] **Step 2:** `workers.yml`: `schedule: cron "*/30 * * * *"` + `workflow_dispatch`; runs `uv run admission-bot run-all` with secrets as env; `concurrency: workers` (no overlapping runs); `timeout-minutes: 10`. README notes GitHub disables scheduled workflows after 60 days without repo activity (push or re-enable once in that window).
- [ ] **Step 3:** README: owner steps (BotFather token, bot as channel admin, admin user id, Gemini + Groq keys, Supabase project + `DATABASE_URL` + service key + `documents` bucket, GitHub secrets, test channel first), commands, how hybrid approval works.
- [ ] **Step 4: Real-source dry run:** `uv run admission-bot check-sources` → all seeded sources OK (fix/disable failing ones); `uv run admission-bot run-all --dry-run` with real Gemini key from `.env` → prints posts; record results.
- [ ] **Step 5: Extraction eval:** hand-label ~20 real notices (incl. 3+ scanned PDFs) in `docs/extraction-eval.md`; target ≥ 90 % correct dates, 0 wrong publishable items; adjust prompt if below.
- [ ] **Step 6: Postgres check (needs owner's Supabase):** `alembic upgrade head` against Supabase → exit 0; anon key cannot read `posts` (RLS).
- [ ] **Step 7: Test channel E2E (owner):** 2–3 days on a private test channel; repeated runs produce no duplicates; then switch `TELEGRAM_CHANNEL_ID` with owner's OK.
- [ ] **Step 8: Commit.**

---
**Next plans (not in this one):** (2) Vercel app — Telegram admin webhook (approve/edit/reject, commands, instant publish) + web admin dashboard; (3) source coverage expansion across all categories.
