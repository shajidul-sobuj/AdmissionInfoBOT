# Step H — Final review fix wave

Source: final whole-branch review (Opus) of a9728a7..4463bac. Same workflow as the other steps:
TDD (failing test first), `uv run pytest -q` + `uv run ruff check .` green, log in LOG.md, never push.
Make one commit per group (H1, H2, H3). Do the groups in order. Every fix needs a regression test.

## H1 — Wrong or duplicate content on the channel (Critical)
1. **False "date change" for multi-instance events** (`edit/editor.py` ~437-503, the `prior` lookup).
   A newer T1 notice "2nd merit list 20 Jan" currently rewrites the "1st merit list 10 Jan" event and
   auto-posts a date_change. Rule:
   - Supersession (update the existing event + date_change post) applies ONLY to single-instance types
     per (cycle, unit): `application_start`, `application_deadline`, `admit_card`, `exam`.
   - For every other type (`merit_list`, `waiting_list`, `result`, `other`, ...), a different date is a
     NEW event (normal new-event path).
   - Even for single-instance types, a date_change goes to `pending_approval` (reason `date_change_review`)
     unless both documents are T1 and the new one is strictly newer (the existing recency rule).
   Test: 1st merit list then 2nd merit list → two events, no date_change post, first event unchanged.
2. **Duplicate notice re-posted because of fee/profile text** (`editor.py` ~724 `elif all_duplicates and not
   pending_profile`, and ~660 `pending_added += 1`).
   - If `all_duplicates` is true, never create a post (whatever pending_profile is).
   - Count `pending_added` only when a NEW pending Change row is actually created (not when one exists).
   Test: same circular (identical facts + fee_bn) processed twice → exactly one post.
3. **Reminder for a superseded date** (`remind/reminder.py` `_create_reminders`).
   Skip an event that has a pending `Change` (entity `timeline_event`, field `date` or `end_date`, status pending).
   Test: event with pending date Change → no reminder.

## H2 — Reminder/publisher correctness (Important)
4. **Unvetted reminder text** (`edit/compose.py` `render_reminder` ~292). If `_text_is_unsafe(display_bn)`
   use `EVENT_LABELS_BN[event_type]` instead; if `time_text` is unsafe, drop it. (Import from editor or move
   `_text_is_unsafe` to a small shared module, e.g. `edit/safety.py`, and re-export from editor.)
5. **Reminder key ignores date** (`reminder.py:52`): key becomes `reminded:{ev.id}:{ev.date.isoformat()}` so an
   extended deadline gets a new reminder. Test: reminded for 24 Jan, date moved to 31 Jan → second reminder.
6. **Stale reminders** (`publish/publisher.py`): before sending, a `kind="reminder"` post whose
   `timeline_event` date (end_date or date) is before today (settings.tz) → `status="expired"`, not sent.
7. **Publisher stops silently** (`publisher.py` ~125-139, `workers.py:32`):
   - `telegram.error.Forbidden`, and `BadRequest` whose message contains "chat not found", plus the
     RuntimeError for missing token/channel id → treat as chat-level: keep post `scheduled`, break, count in
     stats key `channel_unavailable`.
   - Add `channel_unavailable`, `retry_later` and `failed` to `_PARTIAL_COUNT_KEYS` in workers.py, and make
     `run_worker` queue the throttled admin alert (same 6 h throttle) for `partial` runs whose stats have
     `channel_unavailable`, `failed`, `needs_review` or `errors` > 0 (not just quota).
   Tests: Forbidden → post stays scheduled, run partial, one alert.
8. **At-most-once send** (`publisher.py` channel loop): set `post.status = "sending"` + commit BEFORE
   `tg.send_channel`, then `posted`. At the start of `publish()`, posts still `sending` → `failed` with
   error "interrupted during send (may have been delivered)". Add `sending` to the posts status CHECK
   constraint via a NEW alembic migration `0002_post_sending.py` (and the model; drift test must pass).
   A transient error resets the post to `scheduled`.

## H3 — Go-live readiness (Important) + priority deferred minors
9. **Analyst transient failures** (`analyze/analyst.py` ~433-442):
   - `AllProvidersFailed` caused by 5xx/timeout/network, and `httpx.HTTPError` from storage → leave the doc
     `fetched`, increment `doc.attempts`; only after 3 attempts → `needs_review`.
   - `schema.py`: truncate `summary_bn` to 400 chars in a validator instead of rejecting.
10. **Cycles + stopgap approval CLI** (`cli.py`, `registry/`):
    - `admission-bot cycle add <institution_slug> <session> [--activate]` creates/activates an AdmissionCycle.
    - `admission-bot approve <post_id>` → only if status `pending_approval`: `status="scheduled"`,
      `scheduled_for=now`, `decided_by="admin_cli"`, linked document `public=True`.
    - `admission-bot reject <post_id>` → `status="rejected"`, `decided_by="admin_cli"`.
    - `admission-bot pending` lists pending posts (id, kind, reason, first 80 chars).
    Tests with CliRunner on SQLite.
11. **Supabase connection** (`db/session.py` create_engine): for postgres URLs pass
    `connect_args={"prepare_threshold": None}`. README: recommend the **Session pooler** URI (IPv4); say the
    direct URI is IPv6-only and does not work from GitHub Actions.
12. **Runtime limits**: `workers.yml` `timeout-minutes: 25`; Gemini client `http_options` timeout 60 s
    (check google-genai docs for the exact option); a total collector deadline of 8 minutes (stop starting new
    sources after it, stat `deadline_hit`). README: private repos get 2,000 Actions minutes/month — recommend a
    public repo (secrets stay in the Environment) or a 60-min cron.
13. **page_watch** (`collect/collector.py` ~172-183, 229-234): mark a line as seen only if it became a document
    or was judged not admission-related (lines beyond `max_items_per_source` stay unseen for next run). If more
    than 15 lines are new in one run on a source that already has a baseline → store them as baseline (no
    posts) and queue one admin alert "layout change?".
14. **canonical_url** strips `utm_*`, `fbclid`, `gclid` query params. Test.
15. **Collector**: `log.warning` on every source failure; `strip_nul` the error text in `_record_failure`.
16. **Stale WorkerRun**: at the start of `run_all`, WorkerRun rows `running` for > 30 min → `failed`
    ("killed / timed out").
17. **Seed note**: README section "First run" — `init-db`, `seed`, `cycle add ... --activate` for each
    institution with an open session, then `run-all --dry-run`.

Do NOT change: the unsafe-text filter regexes (final), publishable gate rules, R1–R13 behaviour.
When done, append "## Step H" to LOG.md with commits and test count.
