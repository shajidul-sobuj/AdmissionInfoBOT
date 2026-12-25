# Public site rebuild: design

Date: 2026-12-25. Status: approved by the user on 2026-12-25. Replaces the "The pages" and "Visual design" sections of
`2026-12-24-public-webapp-design.md`; its data rules, security rules and freshness targets still hold.
Mockup: `img/2026-12-25-home-mockup.png` (three frames: first visit wide, first visit dark, returning visitor;
sample data). It shows the look; where it differs from this text (order, folding, columns), the text wins.

## Intent and why
The user's earlier site (admissioninfolagbe.vercel.app) has the look and features they like: AIL brand,
GPA eligibility, countdown, calendar, compare. The new `public-web` has the better foundation: verified
data with sources, a real URL per university, offline reading. The user asked for a better public UI with
more features. I read the purpose as: a student quickly learns where they can apply and by when, then
keeps coming back.

## Decided by the user
- Eligibility comes first on the home page for a first-time visitor.
- Rebuild on the existing foundation, keeping the old brand (approach 1).
- **Later the same day: take the old web app's own code from GitHub (`AdmissionInfoLagbeBOT`, `web/`), and
  edit and improve that instead of starting from nothing.** The old repository itself is not changed.
- From the earlier design, still binding: the season is one continuous list, not only a month grid.

## Approaches considered
1. **New UI on the current `public-web` data layer, old brand. Chosen.** Most UI work; no data rework.
2. Keep the green design, add features. Least work; not the look the user likes, loses the brand.
3. Point the old FastAPI site at the new database. Same look; hash URLs are not indexable and a public
   server would hold the database password.

## Goals
- First visit: group + SSC + HSC GPA gives a list of matching universities on the same screen.
- Return visit: own next exam and nearest deadlines first, no form.
- The features listed under Pages. That is the full list; it covers the old site except the AI assistant and
  the personal Gemini key.
- Reading pages work without JavaScript; usable from 360 px; WCAG AA contrast in both themes.

## Non-goals
- AI assistant (the bot's free AI quota is needed for reading notices), accounts, push notifications.
- Moving the old domain, and carrying over data saved in the old site's browser storage. Revisit when the
  domain moves.
- Question banks.

## Anti-goals
- Saying "যোগ্য" when the official text has a condition we cannot check.
- Showing a rule nobody approved, or a rule that no longer matches the official text.
- Any new secret or write path in the public app. It keeps the anon key only.

## Eligibility data
`admission_cycles.eligibility_rules` (jsonb) already exists, is anon-readable, and is empty for all 35
active cycles. 27 cycles have `eligibility_bn` text. **No migration.**

Shape:
```json
{ "version": 1,
  "source_text": "<exact eligibility_bn the rules restate>",
  "units": [ { "label": "বিজ্ঞান (A)", "unit_codes": ["A"], "groups": ["science"],
               "other_groups": "no", "total": 8.0, "total_hi": null,
               "each": 3.5, "ssc": null, "hsc": null, "condition": null } ],
  "merit": { "ssc": 8, "hsc": 12, "exam_max": 100, "source_text": "<exact exam_pattern_bn>" } }
```
`groups` uses `science | humanities | business`, the values the saved plan already has. `other_groups` is
`no | maybe`: the result ceiling for a group not listed. `unit_codes` links a rule to `units.code`; one rule
may cover several codes (CU B, B1 and B2) and may be empty when the cycle has no such unit. A database unit
that no rule names is "unknown". `merit` is optional. All numeric fields are nullable.

- Rules live in the repo as `src/admission_bot/registry/eligibility_2026_27.json`, keyed by institution
  slug, restating only what `eligibility_bn` says. Starting point: `web/app/eligibility.py` in the
  user's GitHub repo `AdmissionInfoLagbeBOT`, re-checked line by line against the live text.
- A CLI command prints a dry-run table (official text beside each rule) and writes only with `--apply`.
  It refuses an institution whose live `eligibility_bn` differs from `source_text`.
- **The user reviews that table before the live write.** Until then the site shows official text only.
- Stale guard: the site ignores rules whose `source_text` differs from the current `eligibility_bn`, and
  the merit formula whose `source_text` differs from `exam_pattern_bn`. A bot update therefore turns the
  automatic check off for that university until the rules are redone.
- Invalid or unknown-version JSON is treated as no rules.

Result per unit, then best unit wins for the university:

| Result | When | Shown as |
|---|---|---|
| no | group not listed and `other_groups` is "no", or any stated minimum is missed | empty bubble, "যোগ্য নয়" |
| maybe | minimums met, but the group is not listed and `other_groups` is "maybe", or `condition` is set (subject grades, pre-selection) or total is between `total` and `total_hi` | half bubble, "শর্ত আছে" + the condition |
| yes | every stated minimum met and no condition | filled bubble, "যোগ্য" |
| unknown | no valid rules | no bubble, "নিয়ম দেখে নাও" + official text |

- Totals compare in hundredths, never raw floats (4.10 + 3.90 must equal 8.00).
- Which groups a unit accepts, when drafting the rules:
  - Text says any group ("সকল বিভাগ", "যেকোনো বিভাগ"): all three listed.
  - Unit named for science or engineering: `science` listed, `other_groups` "no".
  - Unit named for arts, social science, law, business or fine arts: the named group listed (humanities, or
    business; all three for fine arts), `other_groups` "maybe", because science students often may apply but
    the text does not say so.
  - No group named (CoU "B ও C", HSTU, JU, BUP): nothing listed, `other_groups` "maybe".
  The user can change any of them in the review.
- Second-timer switch: `second_time_bn` starting "নেই" gives "no" for every unit; "আছে" changes nothing but
  shows its deduction note; empty gives "maybe".
- Every result screen says the final decision is in the official notice, with its link.

Merit formulas only where the text states them: medical (SSC×8 + HSC×12 + 100), agri (25 + 25 + 100, so
×5 each), JU (SSC×1.5 + HSC×2.5 + 80). Nursing is left out: its text gives ×20 and ×30 with a total of
150, which does not add up. The generic calculator stays.

**Order of release.** The user's rule review and the live write come before the public deploy. If no
university has valid rules, Home leads with "আবেদন চলছে" and the form is not shown.

## Saved universities and units
Saving a university saves all its units; on its page the student can then pick only their units, as the old
site allowed. The plan gains `units: { [slug]: string[] }` (unit codes; absent means not picked). When not
picked, exams of units that come out "no" for the profile are left out, and everything else is kept. The
same set of exams drives the countdown, routine, clash warning, `.ics` and share image. With nothing saved,
the next exam overall skips "no" units when a profile exists. Fees are per university, as today.

## Pages
Bottom bar on phones, top bar from 760 px: হোম, ভার্সিটি, ক্যালেন্ডার, আপডেট, আমার. Tools open from Home and আমার.
Existing URLs stay (`/timeline` is the calendar, `/plan` is আমার). Header: logo, search, theme switch.

- **Home `/`.** First visit: form, results, next exam. Returning (profile saved): profile line with
  "জিপিএ বদলাও", next exam countdown (saved universities first, else overall), own deadlines, results.
  Both then show this week's exams, latest updates, and tools. The server renders the first-visit version;
  switching to the returning version must not visibly flash. Before a GPA is given, the list is "আবেদন
  চলছে" by nearest deadline. Results order: yes/maybe with open applications by deadline, then other
  yes/maybe, then unknown, then no (folded). From 760 px the form and next exam sit side by side.
- **Universities `/universities`.** Search (Bangla, English, short name, aliases); filters: category, আমি
  যোগ্য, আবেদন চলছে, সেভ করা. Rows with bubble, logo, stage, next date, save star.
- **University `/u/[slug]`.** Header with save, add to phone calendar, share, compare, official site; the
  five steps (আবেদন শুরু, শেষ দিন, প্রবেশপত্র, পরীক্ষা, ফলাফল) with dates and portal links; units with
  exam dates; own eligibility per unit; fee, second time, negative marking, centres, exam pattern;
  changes; official notices. Sources stay on every fact, as today.
- **Calendar `/timeline`.** Default view is the whole-season list. Second view: month grid (week starts
  Saturday) with a dot per event type plus a text list for the chosen day. Filters apply to both.
- **Updates `/updates`.** As today, restyled, with "নতুন" on items since the last visit.
- **আমার `/plan`.** Profile, second-timer switch, saved list, exam routine, clash warning (same day or
  consecutive days), fee total, own deadlines (title, date, optional http/https link), `.ics` export, share
  image made in the browser, delete all my data (asks first).
- **Compare `/compare?a=ku&b=ru`.** Two universities side by side: dates, fee, rules, centres. Shareable.
- **Circulars `/circulars`.** All public notices, by university, searchable, paged by 30.
- **Tools `/tools`.** Merit calculator (official formulas, plus the generic one), photo and signature
  resizer, focus timer, syllabus checklist: existing logic, restyled.
- **About `/about`.** Who runs it, where data comes from, what stays in the browser, Telegram, contact.
  Text and contact links are carried over from the old site's own about section.
- **Search.** Header button opens a dialog over universities and pages; `/` key opens it on desktop.

Personal data stays in localStorage under the existing plan key, extended with safe defaults so existing
saved plans still load. GPA never goes in a URL or a request.

## Starting from the old code
- The base is commit `aec8f5d`: `web/static/styles.css` (the "Exam Ticket" design), `app.js`, `tools.js` and
  the logos. The stylesheet comes over as a file and is edited. The JavaScript views become React components
  with the same markup and class names, so the look carries over and each page has its own URL.
- Not taken: the FastAPI server and its repository layer (needs the database password on a public server),
  the hand-typed catalogue (already imported), the AI assistant and the Gemini key code.
- Improvements over the old site: eligibility first on Home, honest "শর্ত আছে" results, stale-rule guard,
  source on every fact, real URLs, season list as the default calendar, offline pages, keyboard and contrast.
- Where the section below and the old stylesheet differ (cards, tickets, corner radius, Home's hero colour),
  the old look wins, except: the OMR bubbles, the contrast rules, no text below 14 px, and no glow effects.

## Visual design
Subject: an anxious 17 to 19-year-old filling in admission papers on a phone. **The one bold element is the
OMR bubble**, the answer-sheet circle every candidate knows. Filled, half and empty bubbles carry
eligibility everywhere; the group picker uses the same shape. Nothing else is decorative.

| Token | Light | Dark | Use |
|---|---|---|---|
| paper | #F3F6FA | #0B1322 | background |
| surface | #FFFFFF | #121D31 | form, bars |
| ink | #12223A | #EEF2F8 | text |
| muted | #56647A | #A0ACBE | secondary text |
| rule | #D5DDE8 | #2A3A56 | dividers |
| blue | #0F6AA6 | #5FB2EC | actions, links |
| gold | #F2B01E | #F5BD3A | current tab, countdown digits on navy, focus ring |
| ok | #157A4C | #4CC98A | eligibility bubble only |
| danger | #B8322A | #FF8A80 | last day, errors |

Gold is never text on a light background. The focus ring needs 3:1 against its surroundings, so in light
theme it is ink, not gold. Type: Anek Bangla 700 for headings, dates and countdown; Hind Siliguri 400/500/600
for text; scale 14, 16, 19, 24, 30, 38. Rows divided by rules, not cards; one bordered form; one navy
countdown block. Left aligned, max 1040 px, long text at most 70 characters. Motion only in answer to an
action. Lucide icons, no emoji. Status is never colour alone. Theme: system by default, switch remembered,
no flash on load. Bangla digits throughout; GPA fields accept Bangla and English digits, and "," as ".".

## States
- Bad GPA (outside 1.00 to 5.00, or not a number): message by the field on blur and on submit, input kept.
- No match: say so plainly and link to the conditions, NU and Open University when their rules match.
- Data unreachable: last cached page, else the existing error text with retry. Missing fact: "এখনো আসেনি".
- Blocked localStorage: works for the visit (existing fallback).

## Checks before it is called done
Unit tests for every eligibility outcome, the stale guard, digit parsing and old saved plans; existing 106
tests stay green; a test that every shipped rule file entry parses and names a known slug; browser check of
every page at 360, 768 and 1200 px in both themes, keyboard only, and with JavaScript off for reading pages.

## Delivery
Branch `public-rebuild`; merge, live rule write and Vercel deploy each need the user's yes. No new runtime
dependency is planned.

## Left to the builder
Component split, how the returning view avoids a flash, share-image drawing, cache keys, test layout.
