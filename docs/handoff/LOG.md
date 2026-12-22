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
