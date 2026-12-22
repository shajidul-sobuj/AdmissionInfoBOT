# Handoff log


## Step A — Task 6 round 2 (SEC20–SEC24)
- **Commit:** `c5da0b8` (`Task 6: analyst round 2 (SEC20-SEC24)`)
- **Tests:** 235 passed (`uv run pytest -q`), `uv run ruff check .` clean.
- **Summary & notes:**
  - **SEC20:** Tier-2 link verification now checks only `is_official_host` and whole URL tokens extracted from the fetched official page (`official_text`), ignoring news `doc.text`/`doc.title`. Token comparison uses rebuilt URL keys (empty path normalized to `/`) rather than substring checks, and strips trailing prose punctuation/unmatched brackets. Also `_confirmed_by_official` now returns `(False, None)` on institution mismatch so wrong-institution pages cannot vouch for links.
  - **SEC21:** `_clean_url` rejects backslash, whitespace, control characters (`<0x20`, `0x7f..0x9f`), userinfo (`@` in netloc), bad ports, and non-http(s) schemes before any host comparison, and rebuilds valid URLs with `urlunsplit`. Both `_confirmed_by_official` (fetch target) and `_links_unverified` (mutating `result.official_notice_url` and `result.links.*` before `Extraction.raw` is saved) keep the rebuilt URL.
  - **SEC22:** `result.official_notice_url` now passes through the exact same `_links_unverified` check as `result.links.*`.
  - **SEC23:** `has_non_date_words` treats Bangla/English weekday names, ordinals, `am`/`pm` (including `a.m.`/`p.m.`), `o'clock`, and Bangla/English time words (e.g. টা, ঘটিকা, সকাল, বিকাল) as date words.
  - **SEC24:** Added `Deferred(QuotaExhausted)` in `llm.py`; `LLMRouter.extract` raises `Deferred` when some provider is exhausted and remaining providers failed only with `UnsupportedInput`. In `analyze()`, `Deferred` rolls back the doc (leaving it `fetched`), sets `stats["quota_exhausted"] = True`, and continues to the next doc, while plain `QuotaExhausted` still breaks the loop. (Flagged `quota_exhausted=True` on `Deferred` so existing `test_router_quota_plus_unsupported_pdf_waits_for_next_run` stays consistent and Task 11 can still report the run as `partial`.)

## Step B — Task 7 (Priority + post rendering)
- **Commit:** `236f36d` (`Task 7: priority classification and Bangla HTML post rendering`)
- **Tests:** 257 passed (`uv run pytest -q`), `uv run ruff check .` clean.
- **Summary & notes:**
  - Added `src/admission_bot/edit/priority.py` (`priority_for`): `category == "private"` always returns `"low"` (matching spec §10); `result`, `admit_card`, and `application_deadline` within 48 h (`0 <= days <= 2` for `date`, or `0 <= delta <= 48h` when both args are `datetime`) return `"urgent"`; `application_start`, `application_deadline` (>48 h / undated), `exam`, `merit_list`, `waiting_list`, `seat_plan`, `registration` return `"normal"`; `other` returns `"low"`.
  - Added `src/admission_bot/edit/compose.py` (`render_post`, `render_digest`, `render_reminder`): HTML-escapes all user/AI text via `text.html_escape`, validates/rebuilds `http(s)` links (and escapes `"` as `&quot;` in `href`), formats dates with `text.bn_date`, includes priority markers (`🔴 জরুরি` / `🟡` / `🟢`), source lines (`✅ সূত্র: অফিসিয়াল ওয়েবসাইট` / `📰 সূত্র: সংবাদমাধ্যম`), `#<SLUG upper>` + Bangla event tags, and `পুরনো → নতুন` on `date_change`.
  - Added optional `summary_bn: str | None = None` to `render_post` (so callers can pass a summary without changing the required signature) and enforced the 4096-char Telegram limit by truncating `summary_bn` first (pre-escape binary search so HTML tags/entities are never split), then long titles/trailing facts if still over budget.
  - Added `tests/test_priority.py` and `tests/test_compose.py`.
