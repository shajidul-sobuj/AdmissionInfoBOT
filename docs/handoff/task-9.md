> **From the plan header.** Its Global Constraints bind this task. The
> rest is context for the whole plan, not work for this task: your
> requirements are the Task 9 section after the line of dashes.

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

### Task 9: Publisher worker + Telegram client

**Files:**
- Create: `src/admission_bot/publish/telegram.py`, `publish/publisher.py`, `tests/test_publisher.py`

**Interfaces:**
- `class Telegram(Protocol)`: `send_channel(text: str) -> int`, `send_admin(text: str, buttons: list[tuple[str,str]] | None = None) -> int`. `TelegramClient(settings)` wraps `telegram.Bot` (async → `asyncio.run` per batch), parse_mode HTML, link previews off. `FakeTelegram` records calls.
- `publish(session, tg: Telegram, settings, now, dry_run: bool) -> dict`:
  - Due `scheduled` channel posts (`scheduled_for <= now`), oldest/urgent first, at most `posts_per_hour − posted_in_last_hour`; success → `posted`, `telegram_message_id`, `posted_at`; error → `failed` + `error`.
  - `alert` posts → `send_admin`.
  - New `pending_approval` posts without `admin_message_id` → `send_admin(text + reason, buttons=[("✅ Approve","ap:<id>"),("✏️ Edit","ed:<id>"),("❌ Reject","rj:<id>")])` (buttons handled by the later webhook plan).
  - `dry_run` → print instead of send, no status changes.

- [ ] **Step 1: Failing tests (FakeTelegram):** `test_due_posts_sent_and_marked`; `test_hourly_cap_8` (10 due → 8 sent, 2 still scheduled) *(Review Focus 5)*; `test_pending_sent_to_admin_once`; `test_alert_goes_to_admin_not_channel`; `test_send_error_marks_failed`; `test_dry_run_changes_nothing`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit.**

