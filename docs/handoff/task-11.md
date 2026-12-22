> **From the plan header.** Its Global Constraints bind this task. The
> rest is context for the whole plan, not work for this task: your
> requirements are the Task 11 section after the line of dashes.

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

### Task 11: Worker runner + CLI

**Files:**
- Create: `src/admission_bot/workers.py`, `src/admission_bot/cli.py`, `tests/test_workers.py`, `tests/test_cli.py`

**Interfaces:**
- `run_worker(name: str, fn: Callable[[], dict], session_factory, dry_run: bool) -> WorkerRun` — records start/finish/status (`success` | `partial` if stats contain `quota_exhausted` or failures | `failed` on exception, error text stored, never re-raised). On `failed`, or `partial` with `quota_exhausted`, creates one `alert` post for the admin (spec §11), at most one per worker per 6 h.
- `run_all(dry_run: bool) -> list[WorkerRun]` — order: collector, analyst, editor, reminder, publisher.
- CLI (`typer`, entry `admission-bot`): `init-db` (alembic upgrade head), `seed`, `run-all [--dry-run]`, `run <worker> [--dry-run]`, `loop --interval 1800`, `check-sources` (fetch each enabled source, print link count / error, exit 1 if any fail).

- [ ] **Step 1: Failing tests:** a worker raising → run `failed` + one admin alert, next worker still runs; second failure within 6 h → no second alert; quota stats → `partial`; `typer.testing.CliRunner` `run-all --dry-run` on SQLite with FakeProvider/FakeTelegram injected via env `ADMISSION_BOT_FAKE=1` exits 0.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit.**

