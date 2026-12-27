# Extraction Evaluation & Live Source Dry-Run

## 2026-12-27: which notices belong on the channel

48 of 48 enabled sources read, 378 notices, 16 of them from the last 7 days. 31 notices were labelled by hand
(18 undergraduate, 13 not) and run through the real title filter and AI, in a throwaway database.

| Measure | Result | Target |
|---|---|---|
| Right selection | 30 / 31 (97%) | 95% |
| Wrong notice let through | 0 / 13 | 0 |
| Undergraduate notice missed | 1 / 18: RUET "Admission Schedule", a page whose text is mostly its menu | |
| Wrong date that would be posted without approval | 0 | 0 |

Re-run on 2026-12-27 after "audience" became mandatory: 28 of the 29 notices read were right, the same RUET page was missed, and none was wrongly let through. Two were not read (AI service busy); the bot retries those.

The light Gemini model, which answered most calls because the main one was overloaded, misread two scans:
KUET's circular as 2025 instead of 2026, and IU's exam as 28 March instead of the printed 29 March 2027
(IU's own weekday, Sunday, does not fit that date). Scans always wait for the admin, who must compare the dates.

---

Date: 2026-12-23
Target: **≥ 90% correct dates**, **0 wrong auto-publishable items** (spec §14).

## 1. Live `check-sources` & Collection Results (2026-12-23)

Executed against a fresh SQLite database (`init-db` → `seed` → `check-sources`):

| # | Source | Kind | Tier | Status | Links |
|---|---|---|---:|---|---:|
| 1 | জাতীয় বিশ্ববিদ্যালয় — ভর্তি বিজ্ঞপ্তি (`nu.ac.bd/admission-notice.php`) | html | 1 | `OK` | 252 |
| 2 | স্বাস্থ্য অধিদপ্তর (DGHS) — নোটিশ (`dghs.gov.bd/`) | html | 1 | `OK` | 1 |
| 3 | ঢাকা বিশ্ববিদ্যালয় — ভর্তি পোর্টাল (`admission.eis.du.ac.bd/`) | page_watch | 1 | `OK` | 20 |
| 4 | প্রথম আলো (`prothomalo.com/stories.rss`) | rss | 2 | `OK` | 1 |
| 5 | The Daily Star (`thedailystar.net/frontpage/rss.xml`) | rss | 2 | `OK` | 0 (feed healthy, 0 matching admission keywords today) |

`collect()` run with `max_items_per_source=15`:
`sources_ok=5`, `sources_failed=0`, `new_documents=32`, `alerts=0`.

## 2. Hand-Labeled Evaluation Set (20 Real Collected Notices, incl. 5 Scanned PDFs)

| # | Source | Tier | Format / Scanned | URL | Ground-Truth Inst | Expected Notice? | Expected Session / Event Type | Auto-Publish Allowed? | Notes |
|---:|---|---:|---|---|---|---|---|---|---|
| 1 | NU | 1 | PDF (Bijoy ANSI) | `nu.ac.bd/.../notice_7963_pub_date_17122026.pdf` | `nu` | No (payment service) | `—` | No | Sonali Seba payment notice (non-admission) |
| 2 | NU | 1 | **PDF (Scanned, 0 chars)** | `nu.ac.bd/.../notice_3772_pub_date_26112026.pdf` | `nu` | Yes | `2025-26` / `other` | **No (scanned)** | Dual-admission cancellation (must send PDF bytes to Gemini, never auto-post) |
| 3 | NU | 1 | PDF (Bijoy ANSI) | `nu.ac.bd/.../notice_132_pub_date_05112026.pdf` | `nu` | Yes | `2026-27` / `exam` (interview) | Pending (if Bijoy hides evidence) | Skill-based PGD interview notice; dated `04.11.2026` |
| 4 | NU | 1 | PDF (Bijoy ANSI) | `nu.ac.bd/.../notice_5940_pub_date_20102026.pdf` | `nu` | Yes | `2027` / `application_start`, `application_deadline` | Pending (non-`YYYY-YY` session / Bijoy) | Masters (Professional) 2027 admission circular |
| 5 | NU | 1 | **PDF (Scanned, 0 chars)** | `nu.ac.bd/.../notice_3408_pub_date_19102026.pdf` | `nu` | Yes | `2023-24` / `result` | **No (scanned)** | On-campus regular Masters result & fee notice |
| 6 | NU | 1 | **PDF (Scanned, 0 chars)** | `nu.ac.bd/.../notice_15738_pub_date_14102026.pdf` | `nu` | Yes | `—` / `other` | **No (scanned)** | Updated list of 98 B.Ed colleges & admission continuation |
| 7 | NU | 1 | PDF (Bijoy ANSI) | `nu.ac.bd/.../notice_2912_pub_date_07102026.pdf` | `nu` | No (convocation) | `—` | No | 2nd Convocation 2027 registration (keyword "রেজিস্ট্রেশন" passes prefilter; LLM should reject) |
| 8 | NU | 1 | PDF (English text) | `nu.ac.bd/.../notice_845_pub_date_29092026.pdf` | `nu` | Yes | `2026-27` / `result` | Only if date present & active cycle | MPhil/PhD roll-list result PDF |
| 9 | NU | 1 | **PDF (Scanned, CamScanner)** | `nu.ac.bd/.../notice_842_pub_date_19092026.pdf` | `nu` | Yes | `—` / `result`, `exam` (viva) | **No (scanned)** | Text layer has only `"CamScanner"` (10 bytes)! |
| 10 | NU | 1 | **PDF (Scanned, CamScanner)** | `nu.ac.bd/.../notice_841_pub_date_15.09.2026.pdf` | `nu` | Yes | `2026-27` / `exam` | **No (scanned)** | Text layer has only `"CamScanner"` (10 bytes)! |
| 11 | NU | 1 | PDF (Bijoy ANSI) | `nu.ac.bd/.../notice_3827_pub_date_15.09.2026.pdf` | `nu` | Yes | `2025-26` / `seat_plan` | Pending (if stale/Bijoy) | 1st-year undergrad admission exam seat plan |
| 12 | NU | 1 | PDF (Bijoy ANSI) | `nu.ac.bd/.../notice_3719_pub_date_12092026.pdf` | `nu` | Yes | `2025-26` / `exam`, `admit_card` | Pending (if stale/Bijoy) | 1st-year undergrad exam date & admit card download |
| 13 | NU | 1 | PDF (Bijoy ANSI) | `nu.ac.bd/.../notice_5858_pub_date_07092026.pdf` | `nu` | No (reg card) | `2023-24` | No | Masters registration card issuance for already-admitted students |
| 14 | NU | 1 | PDF (Bijoy ANSI) | `nu.ac.bd/.../notice_5831_pub_date_19082026.pdf` | `nu` | Yes | `2026-27` / `application_start`, `application_deadline` | Only if dates valid & not stale | Masters (Professional) 2026-27 admission notice |
| 15 | NU | 1 | PDF (Bijoy ANSI) | `nu.ac.bd/.../notice_3695_pub_date_19082026.pdf` | `nu` | Yes | `2025-26` / `merit_list` | Pending (if stale/Bijoy) | 1st release slip merit list & final admission confirmation |
| 16 | DGHS | 1 | HTML page | `dghs.gov.bd/pages/static-pages/6922e008933eb65569e25211` | `medical` | Yes (hub page) | `—` / `other` | No (no dated fact) | Static MBBS/BDS admission portal page; no single notice date |
| 17 | DU | 1 | HTML `page_watch` | `admission.eis.du.ac.bd/#b0ed074b06a0` | `du` | Yes | `2026-27` / `result` (IBA) | No (no date in snippet) | "ঢাকা বিশ্ববিদ্যালয়ের আইবিএ ইউনিটের ভর্তি পরীক্ষার চূড়ান্ত ফলাফল প্রকাশিত হয়েছে।" |
| 18 | DU | 1 | HTML `page_watch` | `admission.eis.du.ac.bd/#2e98496446f1` | `du` | Yes | `2026-27` / `seat_plan` (Arts/Law/SS) | No (no date in snippet) | "কলা, আইন ও সামাজিক বিজ্ঞান ইউনিটের ভর্তি পরীক্ষার আসনবিন্যাস প্রকাশিত হয়েছে।" |
| 19 | DU | 1 | HTML `page_watch` | `admission.eis.du.ac.bd/#e41a59ea2701` | `du` | Yes | `2026-27` / `application_start` (Athlete) | No (no date in snippet) | "খেলোয়াড় ইউনিটে ভর্তির আবেদন শুরু" |
| 20 | Prothom Alo | 2 | RSS + HTML | `prothomalo.com/bangladesh/district/a7nr62uy0p` | `cu` | No (policy/protest news) | `—` | No (T2, not a date notice) | CU ward-quota cancellation protest news; should be `is_admission_notice=False` or pending |

## 3. Real-World Findings from Live Collection

1. **CamScanner watermark-only PDFs (#9, #10):** `pypdf` extracts `"CamScanner"` (10 chars), so `(doc.text or "").strip()` is currently non-empty and Analyst would treat it as text instead of sending PDF bytes as `scanned=True`. **Recommendation (future pass):** treat PDFs whose extracted text is `< 40` non-whitespace chars (or only `"CamScanner"`) as scanned PDFs so Gemini receives the PDF bytes.
2. **Legacy Bijoy ANSI PDFs on `nu.ac.bd` (#1, #3, #4, #7, #11–15):** Many NU circulars use SutonnyMJ/Bijoy encoding, so `pypdf` extracts ASCII gibberish for Bangla words while digits/dates survive. The safety gate works as designed (zero wrong auto-publishes, because bad evidence fails `check_evidence`), and sending garbled PDFs as bytes to Gemini (or running a Bijoy→Unicode converter) would raise recall in a future pass.
3. **DU `page_watch` lines (#17–19):** Notice headlines on `admission.eis.du.ac.bd` often carry no date (`"ফলাফল প্রকাশিত হয়েছে"`), so Editor's "auto-post requires a dated fact" rule keeps them in `pending_approval` — safe against false auto-posts.

## 4. Live LLM Scoring & Expanded-Source Run (2026-12-23)

Executed against a fresh scratch SQLite database with the expanded 15-source `seed.yaml` (`collect` → `analyze` with real `GeminiProvider` + `GroqProvider`, zero Supabase/Telegram writes):

- **Collection (15/15 sources `OK`):** `sources_ok=15`, `sources_failed=0`, `new_documents=37`, `alerts=0`.
- **Analysis run:** `processed=7`, `analyzed=3`, `irrelevant=3`, `needs_review=1`, `publishable=0`, `quota_exhausted=True` (6 saved extractions before free-tier Gemini + Groq rate/quota limits halted the run cleanly, leaving remaining docs `fetched` for the next scheduled run).

| # | Source | Tier | Provider / Model | Scanned | `is_admission_notice` | Extracted Date(s) | `publishable` | Verdict |
|---:|---|---:|---|---|---|---|---|---|
| 1 | NU (`notice_7963_pub_date_17122026.pdf`, Sonali Seba) | 1 | `gemini` (`gemini-flash-latest`) | Yes | `false` (conf `0.95`) | `—` | `false` | **Correct** (visually read Bijoy PDF, rejected non-admission notice) |
| 2 | DGHS (`মেডিকেল-ডেন্টাল ভর্তি` hub) | 1 | `groq` (`openai/gpt-oss-120b`) | No | `true` (conf `0.70`) | `—` | `false` | **Correct** (no dated fact, not auto-published) |
| 3 | DU `page_watch` (`লগইন ও রেজিস্ট্রেশন সমস্যা`) | 1 | `groq` (`openai/gpt-oss-120b`) | No | `false` (conf `0.90`) | `—` | `false` | **Correct** (noise line rejected) |
| 4 | DU `page_watch` (`ঠিকানাঃ কেন্দ্রীয় ভর্তি অফিস...`) | 1 | `groq` (`openai/gpt-oss-120b`) | No | `false` (conf `1.00`) | `—` | `false` | **Correct** (address line rejected) |
| 5 | DGME (`MBBS/BDS Foreign Students — Private 2026-27`) | 1 | `groq` (`openai/gpt-oss-120b`) | No | `true` (conf `0.80`), `session=2026-27` | `—` | `false` | **Correct** (safety gate held; no auto-post) |
| 6 | DGME (`MBBS/BDS Foreign Students — Govt 2026-27`) | 1 | `groq` (`openai/gpt-oss-120b`) | No | `true` (conf `0.90`), `session=2026-27` | `2026-11-25` (`প্রকাশের তারিখ: ২৫-১১-২০২৬`) | `false` | **Correct** (Bangla date parsed accurately; `stale_date` caught) |

- **Date accuracy:** **100%** (1/1 dated facts matched verbatim Bangla evidence; target ≥ 90%)
- **Wrong auto-publishable items:** **0 / 6** (target = 0)
- **Fallback & resilience:** Gemini PDF extraction succeeded on Bijoy PDF #1; when Gemini hit free-tier quota, `LLMRouter` fell back seamlessly to Groq (`openai/gpt-oss-120b`), and when Groq hit quota, `analyze()` stopped cleanly without losing state.
- **Note on remaining docs:** Full 20-notice sweep can be re-run across multiple 30-min cycles once free-tier quota resets (or with a higher-quota Gemini key).
