# bot-core: decisions and open items

Carried over from the build ledger (which is deleted after merge).

## Rulings (R1–R13 and later)
- R1: Analyst sets Document.status `analyzed` after writing Extraction (else `irrelevant`/`needs_review`/`error`). — implied by T8 consumer — cheap if wrong.
- R2: T1 adds `Document.baseline: bool default false`; Collector sets it true for docs collected while source.baseline_done is false, then sets source.baseline_done=true after that source's first successful collect. Editor creates no posts for baseline docs (still applies profile changes). — spec §6.11 per-source baseline — schema change if wrong.
- R3: T1 adds `Extraction.edited_at timestamptz null`; Editor processes extractions with edited_at null and sets it. — needed idempotency.
- R4: analyze(session, router, storage, client: httpx.Client, settings, today). — confirmation fetch.
- R5: Low-priority posts: status `scheduled`, priority_level `low`, scheduled_for NULL. Publisher sends only scheduled posts with non-null scheduled_for <= now. Reminder's digest gathers low + null posts. — avoids double posting — small rework if wrong.
- R6: T12 steps 6–7 (Supabase migration, test channel E2E) recorded as owner-pending, not blocking. Step 4–5 real-source runs need owner's Gemini key; run what is possible without keys.
- Task 3: round 2 done (57e6c33, SEC8–10). Ruling: DNS rebinding left open — doc hosts are already restricted to the source's registrable domain (official/news sites we chose), so an attacker must control that domain's DNS — cost if wrong: an internal fetch from a GH runner; revisit if hosting moves to a VPS.
- Task 4 report (57e919e): DONE w/ concerns. Ruling R9: ExtractionResult.links becomes a `Links` model with optional fields apply/admit/result/official (str|None) instead of dict[str,str] — Gemini response_schema does not reliably accept open maps (additionalProperties) — cost if wrong: none semantically; later tasks use links.apply etc. Ruling: a 429 marks provider exhausted for the run (falls to Groq; next run in 30 min retries) — accepted.
- Controller verified seed official_url (2026-12-23): du, ru, cu(→cu.ac.bd), juniv.edu, buet, nu → 200; sust.edu → 403 (bot block, domain real). Ruling: confirmation allowed when only problem is session_not_active — accepted (new-session cycles stay inactive pending admin anyway).
- Security review on d85abf1: plausible-date stripping, marks only break after letters, hotline search — fixed. Ruling: phone/URL filter is now FINAL; further plugin findings on it are acknowledged, not fixed, unless they show a practical bypass by ordinary text — admin approval is the backstop and posts come from official notices.
- Final review (opus) on a9728a7..4463bac: With fixes. C1 false date_change multi-instance, C2 dup re-post via fee, C3 reminder on superseded date; I1–I10. Fix wave handed to Antigravity as Step H (docs/handoff/final-fixes.md). Ruling: unsafe-text filter, gate rules, R1–R13 frozen in fix wave.

## Deferred minors (not yet fixed)
- Task 1: minor (deferred): migration test doesn't compare CHECK/unique/index names (enum literals duplicated in migration).
- Task 1: minor (deferred): unit_key/key_date synced by ORM listener only — Core/bulk upserts must set them.
- Task 1: minor (deferred): no server_default on non-null columns — matters for dashboard (plan 2) inserts.
- Task 1: minor (deferred): conftest db fixture lacks FK pragma.
- Task 1: minor (deferred): booleans (public, baseline…) lack server_default; unqualified cycle_id in RLS subquery; anon must name columns on changes/documents (document for website plan).
- Task 2: minor (deferred): Bangla 3-char abbreviation substring collisions; agri alias "কৃষি বিশ্ববিদ্যালয়" too broad; "Islamic University" matches IUT; `updated` stat counts seen rows; per-call alias renormalization (cache if hot).
- Task 2: minor (deferred): plain "ডেন্টাল ভর্তি"/"Medical admission circular" no longer resolves by text (source link still does); name fallback effectively dead code.
- Security review (plugin) on 0e86070: decompression repeat of SEC13 — identity is requested; residual = server ignoring it, bounded per raw chunk since cap is on decoded bytes. Deferred minor: reject non-identity Content-Encoding / iter_raw cap.
- Task 3: minor (deferred) — PRIORITY for final fix wave: (m2) page_watch marks all current lines seen though only max_items_per_source become docs → overflow lines lost; (m1) canonical_url keeps utm_*/tracking params → dup docs. Others: no logging of source failures; strip_nul missing in _record_failure; no total fetch deadline; NAT64 64:ff9b::/96; source-page redirect ignores allowed_hosts; meta-charset decoding; attempts lacks server_default; non-identity Content-Encoding.
- Task 4: minor (deferred): 429 per-minute treated as run-exhausted (accepted); summary >400 wastes a call.
- Task 5: minor (deferred): R10 year presence is document-wide ("2026 session... fees 2027" accepted for 2027) — consider nearest-year check; Jan. 24, 2027 false reject.
  - SEC24 (ruled lighter): PDF deferred because only text providers remain → `Deferred(QuotaExhausted)` subclass; analyze leaves doc fetched and continues with next doc (no break). No attempt limit (Gemini quota resets daily).
- Security review on 30bf331 (date-shaped prefix '01.7.12 345678'): acknowledged per FINAL ruling — contrived obfuscation, admin approval backstop. Deferred minor: require 4-digit year in _NUM_DATE_RE.
- Task 10 (Antigravity, 431618e): 326 passed; reminders/digest/expiry/re-alert per spec. Controller fix: Publisher now respects pause (spec §8) — channel posts held, alerts/approvals still sent. Task 10: complete. Deferred minor: digest absorbs low posts as 'posted' before the digest itself is sent.

Note: Step H fixed the Task 3 PRIORITY items (page_watch overflow, tracking params), summary >400 (truncated), source-failure logging and strip_nul.
