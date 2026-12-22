# Admission Info Bot — Design

Date: 2026-12-22 · Status: draft for owner approval

## 1. Intent (why)
The owner runs a Telegram channel that shares Bangladesh admission news (application start/end,
registration, admit card, exam date, seat plan, result, merit/waiting list, fee/eligibility changes).
They are too busy to collect it by hand. They want software that acts as the channel's **admin**:
collect from sources → list → verify → prioritize → write a Bangla post → publish, with real
(official) information only.

The same database will later power a **public website for students** (like the owner's earlier site
admissioninfolagbe.vercel.app: institution pages with unit-wise timeline, exam countdown, fees,
eligibility/GPA check, notices, "what changed" log). The website is a later, separate project; this
project must store data in the shape that website needs.

Everything is built from scratch. The only thing reused is the owner's Supabase **account**: a new
project/database is created there.

## 2. Goals
1. Collect admission notices automatically from official sites (tier 1) and news (tier 2), including
   PDF notices (many are scanned images).
2. Understand each notice with AI: institution, unit, session, event type, dates/times, links,
   fee/eligibility if present; Bangla summary.
3. Verify before anything is published (rules in §6). No hallucinated dates reach the channel.
4. Keep a structured admission profile per institution per session, updated from notices, with a
   change log ("কী বদলেছে").
5. Prioritize and publish well-formatted Bangla posts; hybrid approval (§6); reminders and a daily
   digest.
6. Admin control from Telegram (instant buttons/commands) and a web admin dashboard that shows what
   each worker did, what is queued, pending, posted, and all collected data.
7. Run 24/7 on free tiers.

## 3. Non-goals (this project)
- The public student website (later project; only the schema and public read access are prepared).
- Users subscribing to the bot, user accounts, AI Q&A assistant for students.
- Covering every institution on day one: coverage grows source by source (milestone 6).
- Paid infrastructure or paid AI.

## 4. Anti-goals (failure even if it "works")
- A wrong date, fake notice, or another institution's info posted to the channel.
- Duplicate posts of the same news, or flooding the channel.
- Silent failure: a source or worker breaks and nobody notices.
- Copying news articles verbatim (copyright) — summarize and link instead.
- Secrets in code, logs, or chat.

## 5. Constraints
- Free: Gemini API free tier (primary, multimodal → can read scanned PDFs/images), Groq free tier
  (text fallback), Supabase free (500 MB DB, 1 GB storage, 2 active projects per account), GitHub
  Actions, Vercel Hobby. Free-tier limits change often → every external quota is configurable and
  the system degrades gracefully (items wait in queue, never get lost).
- Language: posts and summaries in Bangla; timezone Asia/Dhaka.
- Some official sites block bots (e.g. GST and CU admission sites returned HTTP 403; some .gov.bd
  sites have broken TLS chains). Such institutions are covered via news (tier 2) plus official-link
  confirmation (§6.4) until a working official source is found.
- Owner decisions already made: hybrid approval; coverage = public universities (incl. GST,
  engineering, agri clusters), medical/dental, National University, private/others; free AI
  (Gemini/Groq); free hosting; web admin dashboard.

## 6. Verification rules (core)
1. **Source tiers:** T1 official (`*.ac.bd`, `*.gov.bd`, `*.edu.bd`, teletalk portals, official
   admission portals listed in the registry); T2 reputed news (configured list); T3 anything else.
2. **Structured extraction:** AI must return strict JSON (schema-validated) including, for every
   date, the **verbatim evidence snippet** from the document.
3. **Deterministic evidence check:** each extracted date must (a) have its evidence snippet present
   in the document text (Bangla/English digits and spelling normalized) and (b) the date must be
   derivable from that snippet. For scanned PDFs (no text layer) the AI's transcription is stored and
   the check runs against it, but such items are never auto-published.
4. **Official-link confirmation:** a T2 news item that links/names an official notice → the bot
   fetches the official page/PDF; if it confirms the facts, the item is treated as T1-confirmed.
5. **Validation:** institution resolves to the registry; dates plausible (not stale, not absurdly far);
   session matches current cycle; links reachable.
6. **Auto-publish only if:** T1 (or T1-confirmed) + evidence check passed + validation passed +
   confidence ≥ threshold (default 0.8) + not a duplicate + auto-publish not paused.
   Everything else → admin approval queue.
7. **Profile changes:** dates/links from auto-publishable items update the profile automatically;
   fee, eligibility and exam pattern always need admin approval. Every applied change is logged
   (old → new, document, who/what). *(Builder call)* A value's `verification` is `official` (came
   from an auto-publishable T1 item), `admin_approved`, or `unverified`. A **newer official notice
   from the same institution** that changes a date supersedes the old value: auto-applied +
   auto "তারিখ পরিবর্তন" post. Conflicts go to approval: two sources disagreeing at the same time,
   a T2/T3 item contradicting an official/admin value, or any change to an `admin_approved` value.
8. **Dedup:** same document (canonical URL / content hash) is processed once; the same fact from a
   second source is attached as corroboration, not re-posted. A changed date produces one
   "সংশোধনী/তারিখ পরিবর্তন" post.

9. **Unactioned approvals** *(builder call)*: unapproved items are **never** published
   automatically. Urgent items re-alert the admin after 2 h (once); items expire (status
   `expired`, visible in dashboard) when their event date passes or after 7 days. Approving an
   item posts it immediately regardless of priority (the owner chose it).
10. **Active cycles** *(builder call)*: an institution can have several active cycles at once
   (e.g. 2025-26 results/waiting list while 2026-27 applications open). A notice must match one
   of the institution's active cycles; a notice for a new session proposes a new cycle (admin
   approval), it is never silently dropped.
11. **First run / backfill** *(builder call)*: the first run for each source (and for any newly
   added source) is a **silent baseline**: documents are stored and analysed to fill profiles and
   the change log, but no posts are created. Only items found after the baseline are posted.
   Rate cap: at most 8 channel posts per hour (configurable); overflow waits for the next slot.

## 7. Approaches considered
| Approach | Trade-off |
|---|---|
| One monolithic bot program | Simple to start, but one failure stops everything and it is hard to see which step went wrong ("hijbiji"). |
| Several separate Telegram bots / codebases | Isolation, but duplicate code, many tokens/deploys, confusing for channel readers. |
| **One codebase, separate workers connected by a DB queue, one Telegram bot identity** ✅ | Each worker small and independently failing/observable; dashboard can show per-worker activity; one bot for humans. Slightly more upfront structure. |

Owner handed the "how" to the builder; chosen: the third.

## 8. Architecture
Workers (Python, one package), each with its own run record (`worker_runs`) and isolated failure:

| Worker | Does | Runs |
|---|---|---|
| **Collector** | Fetch sources (HTML link lists, RSS, page-change watch, JSON endpoints); new documents → queue; download PDFs to Supabase Storage; source health | GitHub Actions cron |
| **Analyst** | AI extraction (Gemini, PDFs as file input; Groq fallback on text), evidence check, validation, dedup/corroboration, official-link confirmation; produces facts + proposed profile changes | GitHub Actions cron |
| **Editor** | Applies allowed profile changes, decides auto vs approval, priority, writes Bangla post text | GitHub Actions cron |
| **Publisher** | Sends due posts to the channel, records message ids, respects pause and rate limits | GitHub Actions cron |
| **Reminder** | Creates reminder posts (deadline/exam/admit/result in next 24 h) and the daily digest | GitHub Actions cron |
| **Admin bot** | Telegram webhook: approve/edit/reject buttons, commands, alerts; on approve publishes immediately | Vercel (Next.js route handler), instant |

- One cron workflow (every 30 min) runs Collector → Analyst → Editor → Reminder → Publisher in
  sequence; a failing worker is recorded and the rest still run. Workers can also be run singly
  (`admission-bot run <worker>`) and in a loop mode for a future VPS.
- Telegram uses a **webhook** (so no polling); because the webhook lives on Vercel, approvals and
  commands respond instantly while batch work stays on Actions.
- The web admin dashboard (Next.js on Vercel, Supabase Auth, owner-only) shares the Vercel project
  with the webhook.

## 9. Data model (PostgreSQL / Supabase)
Website-facing (public read of published/verified rows via RLS):
- `institutions` — slug, name_bn, name_en, short, category (public|gst|engineering|agri|medical|nu|
  private|college|degree|other), aliases[], popularity_tier, official_url, logo_url, accent, active.
- `admission_cycles` — institution × session (e.g. "2026-27"): apply_url, admit_url, result_url,
  application_fee_bn, eligibility_bn, eligibility_rules (jsonb, GPA thresholds per group),
  exam_pattern_bn, negative_marking_bn, second_time_bn, exam_centers_bn, status, verified_at.
- `units` — cycle × unit code/name (e.g. "C — বাণিজ্য").
- `timeline_events` — cycle, unit (nullable), event_type (application_start|application_deadline|
  registration|admit_card|exam|seat_plan|result|merit_list|waiting_list|other), date/datetime or
  range, display text, status, verification, source document.
- `documents` — notices: source, url, title, published_at, content_hash, text, storage path (PDF),
  tier, processing status (queue state), institution.
- `changes` — field-level change log (entity, field, old, new, document, status pending|applied|
  rejected, decided_by).

Bot-internal (no public access):
- `sources` — url, kind, tier, institution, parser config, enabled, health (last success, fail count,
  last error).
- `extractions` — per document: provider, model, raw JSON, evidence-check and validation results,
  confidence (audit trail).
- `posts` — kind (new_notice|date_change|correction|reminder|digest|manual), text, status
  (pending_approval|scheduled|posted|rejected|failed|expired), priority, reason, links to document/event,
  telegram/admin message ids, decided_by.
- `worker_runs` — worker, started/finished, status, stats, errors.
- `settings` — key/value (pause flag, thresholds, quotas).
- `admins` — dashboard owner(s) (Supabase auth user id).

Rules: identity/uuid keys, timestamptz, FKs with explicit on-delete, CHECK constraints for enums,
unique keys for dedup (document hash; event per cycle/unit/type/date), migrations versioned in repo,
RLS enabled on every table.

## 10. Posts
Bangla, HTML formatted, short: priority marker, institution — unit, what happened, key date(s) in
Bangla numerals, official link, source label (অফিসিয়াল/সংবাদ), hashtags. Kinds: new notice, date
change/correction, reminder (24 h before deadline/exam/admit/result), daily digest (low-priority
items, one post in the evening). Priority: result/admit card/deadline ≤48 h = urgent (post now);
application start/exam announcement = normal (post now); low (minor notices, private) = digest.

## 11. Admin interfaces
- **Telegram (owner only, by user id):** each approval item shows the draft post, source, tier,
  reasons it needs review, with ✅ Approve / ✏️ Edit / ❌ Reject. Commands: /pending, /stats,
  /sources, /pause, /resume, /post. Alerts: source failing ≥3 times, worker failure, AI quota
  exhausted. Buttons are idempotent.
- **Web dashboard (owner only, Supabase Auth):** Overview (today, last runs, errors); Workers (per
  worker run history and stats); Posts (pending/scheduled/posted/rejected, approve/edit/reject, link
  to Telegram); Changes (pending profile changes, approve/reject); Documents & extractions (raw
  data, AI output, check results); Institutions & cycles (view/edit profiles); Sources (health,
  enable/disable, tier); Settings (pause, thresholds).

## 12. Hosting & secrets
- Supabase (new project in owner's existing account): DB + Storage + Auth.
- GitHub Actions (private repo) for workers, every 30 min; minutes budget watched (~2,000 free
  min/month for private repos; if exceeded, make the repo public — it contains no secrets — or
  lower frequency).
- Vercel Hobby: dashboard + Telegram webhook.
- Secrets only in GitHub Secrets / Vercel env / local `.env` (gitignored): Telegram bot token,
  channel id, admin user id, Gemini key, Groq key, Supabase DB URL + service key (server-side only),
  webhook secret token.

## 13. Milestones (bot first)
1. Repo, schema + migrations, seed registry, Collector (+ PDF storage, source health).
2. Analyst: AI extraction, evidence check, validation, dedup, official-link confirmation.
3. Editor + Publisher + Admin bot webhook (approval flow) on a private test channel.
4. Reminder + digest; GitHub Actions deploy; alerts.
5. Web admin dashboard.
6. Coverage expansion: research and add official sources for all categories, one by one, each
   checked with `check-sources`.
(Later, separate project: public student website on the same DB.)

## 14. Verification (how we know it works)
- Unit tests: parsers on saved real pages, digit/date normalization, evidence check (must reject a
  wrong date), dedup keys, priority, auto-vs-approval rule, post rendering.
- Extraction eval: ~20 real notices hand-labelled (incl. scanned PDFs); target ≥90 % correct dates,
  0 wrong auto-publishable items.
- Dry run: real sources, posts printed instead of sent.
- End-to-end on a private test channel for 2–3 days (approve/reject/edit, reminders, no duplicates on
  repeated runs) before switching to the live channel with the owner's OK.

## 15. Seed data *(builder call)*
From scratch (the old site is not imported). Institution registry compiled from public official
sources, starting with the most-followed (DU, RU, CU, JU, BUET, CKRUET, SUST, GST, agri cluster,
NU, medical/dental, nursing, BUP, IU, JnU, KU), then expanding; editable in the dashboard.
Trusted news (T2) starting list: Prothom Alo, Samakal, The Daily Star, bdnews24, Ittefaq,
Jugantor, Kaler Kantho, Dhaka Tribune — editable. T2 never auto-publishes, so a weak outlet can
only add items to the approval queue.

## 16. Setup prerequisite
Supabase free plan allows 2 active projects per account: confirm a free slot (or pause an old
project) before milestone 1.

## 17. Left to the builder
Library choices, prompt wording, parser details per source, exact table/column names beyond the
above, dashboard visual design (clean, Bangla-first, mobile-friendly), test structure.
