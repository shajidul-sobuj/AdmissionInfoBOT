# Public student web app — design

Date: 2026-12-24 · Status: draft for approval

## Intent and why
Students follow @Admission_Info_Lagbe for admission news. A public website gives them one organised place
for everything the bot already collects: each university's admission steps, one timeline of the whole
admission season, a personal plan, and small planning tools. The channel's value is trust, so the site
shows **only information the bot verified from official sources** (or the admin approved), and every date
links to the official notice it came from. Growth goal: students come for the dates and stay for the tools.

One backend: the bot keeps collecting and verifying into the same Supabase database; whatever passes its
checks appears on the site automatically. The site never writes to the database.

## Goals
- Bangla-first, fast on cheap phones and slow connections, installable (PWA), readable offline with the
  last loaded data.
- Pages: Home, Universities (list + one page per university), Timeline, My plan, Tools, Updates.
- Every date, fee and rule shown with its source (official notice link) or not shown.
- Personal data (saved universities, GPA, group) stays in the student's browser. No login, no accounts.

## Non-goals (this version)
- Question banks, MCQ practice, past papers (needs sourced, checked content: a separate project).
- AI chat helper (later; must be grounded in the same verified data).
- Student accounts, comments, push notifications from the site.
- Any write path from the public site to the database.

## Anti-goals (failure even if it "works")
- Showing a date, fee or eligibility rule that has no official source, or inventing one (the earlier
  AdmissionInfoLagbeBOT portal's hand-typed "verified" catalog is the example not to repeat).
- Exposing internal data: admin decisions (`decided_by`), raw notice text, errors, unapproved changes,
  pending posts.
- Holding a database password or service key in the public app.
- Public traffic slowing down or overloading the bot's database.

## Constraints
- Same Supabase project as the bot and admin dashboard; public app uses the **anon key only**.
- What anon may read is decided by the database (RLS + column grants from migration 0001):
  - `institutions` where `active`; all columns.
  - `admission_cycles` where active and the institution is active; all columns (fees, eligibility,
    exam pattern, centres, apply/admit/result URLs, `verified_at`).
  - `units` of active cycles.
  - `timeline_events` where `verification in ('official','admin_approved')` and the cycle is active
    (date, end_date, time_text, event_type, unit, display text, document_id).
  - `documents` where `public`; columns id, institution_id, url, title, published_at, tier,
    storage_path, created_at.
  - `changes` where `status = 'applied'` and the cycle is active (old → new, field, document_id).
  - Not readable by anon today: `posts`, `event_documents`, `sources`, `worker_runs`, `settings`.
- Stack: Next.js (same major version and conventions as `dashboard/`, including Cache Components),
  Tailwind, Noto Sans Bengali, lucide icons, vitest. Own Vercel project, region near Supabase.
- Free tiers: Supabase free plan, Vercel Hobby.

## Approaches considered
- **A. Separate Next.js app in this repo (`public-web/`), anon key + RLS — chosen.** Safest for a public
  site (no secrets; the database enforces what is public), matches the dashboard stack, cacheable.
  Cost: a second deploy.
- B. Public pages inside the admin dashboard. One deploy, but public traffic shares an app with admin
  powers and the admin session proxy; one routing mistake exposes admin pages; caching is harder.
- C. Revive the old FastAPI + vanilla JS portal. Features exist, but it is built around the hand-typed
  catalog, keeps a full database URL on the public server, and uses a different stack.

The user chose A ("build with best one"), with one shared backend.

## Decided by the user
- Timeline is **one continuous list of the whole admission season**, not a month grid (see Timeline).
- Learning tools this version = **admission planning tools**; practice content later.
- Bot-collected, verified information flows to the site automatically.

## The pages
**Home** — today's date; "আবেদন চলছে" (applications open now, with days left); next 7 days of events;
countdown to the student's next saved exam (or the next exam overall); latest updates.

**Universities** — searchable list (Bangla/English name, short name, aliases), filter by category
(public, engineering, medical, GST, agri, NU, private …), "শুধু সেভ করা", "আবেদন চলছে", and, when the
student entered a GPA, "আমি যোগ্য" (only where machine-readable rules exist). Each card: logo, name,
current stage ("আবেদন চলছে · শেষ ১০ জানু", "পরীক্ষা ১৮ দিন পরে", "তথ্য আসছে").

**University page** (`/u/<slug>`, shareable) — admission steps for the active cycle (apply → admit card
→ exam → result → merit list) built from timeline events; units with their own dates; fees, eligibility,
exam pattern, negative marking, second-time rule, exam centres from the cycle; official links (apply /
admit / result); recent changes (old → new, applied only); official notices (public documents). Each
fact carries a "সূত্র" link; a missing fact shows "এখনো আসেনি", never a guess.

**Timeline** (`/timeline`) — every verified event of active cycles in one scrolling list, ordered by date,
month headings as dividers; opens scrolled to today; past items folded above ("অতীত দেখুন"). Row: date
with weekday, event type, university + unit, status chip (চলছে / শেষ দিন / আজ / শেষ), source link.
Ranges (end_date) are one row, "চলছে" while open. Filters: all / only saved; event type (application,
admit card, exam, result, merit); category. A date changed by an applied change shows old crossed out
→ new. "ফোনের ক্যালেন্ডারে যোগ করুন" exports saved items as `.ics` with a reminder the day before.

**My plan** (`/plan`) — group (science / humanities / business) and SSC/HSC GPA stored in localStorage;
saved universities and units; exam clash warning (two saved exams on the same day, or consecutive days);
application-fee total of saved items (from cycle fee text only when it parses to a number, else shown
as text); export plan `.ics`. No server storage.

**Tools** (`/tools`) — client-only:
- Merit score calculator: only formulas a circular states; each formula names its source notice. Until
  the bot stores formulas (`admission_cycles.eligibility_rules` or similar), ship with none rather than
  typed-in guesses, plus a generic "GPA × weight + marks" calculator clearly labelled as a helper.
- Photo and signature resizer to required pixel size and KB limit, entirely in the browser.
- Focus timer and a personal syllabus checklist (localStorage).

**Updates** (`/updates`) — latest public notices (documents) and applied changes, newest first, each with
its official link. Channel posts are not anon-readable today; showing them needs a narrow public view
(see Data changes) — optional for v1.

## Data changes needed (small, additive)
- Optional public view or security-definer function for recent **posted** channel posts (text,
  telegram_message_id, posted_at; never pending, rejected or alert posts) so Updates can mirror the channel.
- Logos: `institutions.logo_url` holds `/logos/<slug>.<ext>`; the public app ships its own copy of
  `dashboard/public/logos` (or a shared folder) and renders only that path pattern.
- No other schema change; everything else is already public by RLS.

## Freshness and load
- Server-render with short caching (revalidate every few minutes) so a traffic spike hits the CDN, not
  Supabase. Freshness target: a new verified date appears on the site within ~10 minutes.
- Pages degrade to "তথ্য আনতে সমস্যা, একটু পরে আবার চেষ্টা করুন" with the last cached data when Supabase
  is unreachable; the PWA shows the last data offline.

## Quality bar
- Mobile first (360 px), touch targets ≥ 44 px, Bangla digits and dates (Dhaka time, weekday names),
  4.5:1 contrast, keyboard and screen-reader usable, works without JavaScript for reading pages.
- Light and dark themes. SEO: per-university page titles and descriptions in Bangla; sitemap.

## Phase 1 (before the public site): date entry in the admin dashboard — decided by the user
Today there are 0 timeline events and 0 units, so the user chose to build date entry first and launch the
site with real dates.
- On the Institutions page, each cycle gets: add / edit / delete **units** (code, Bangla name), and
  add / edit / delete **timeline events** (event type, unit or "সব ইউনিট", date, optional end date, time
  text, short Bangla text, optional official notice from that institution's documents).
- Events the admin enters are saved as `verification = 'admin_approved'`, which makes them public.
  Bot-made `unverified` events show an "অনুমোদন দিন" button that sets them to `admin_approved`.
- Writes go straight through supabase-js; the `admin_all` RLS policy already allows admins to write
  these tables, so **no migration is needed for phase 1**. The dashboard must fill the derived columns
  itself: `unit_key = unit_id ?? 0`, `key_date = date ?? 1900-01-01` (`NO_DATE`; the bot sets them in an ORM hook).
  A duplicate (same cycle, unit, type, date) shows a clear Bangla error instead of failing silently.
- Each saved event links to its official notice where one exists, so the source rule above holds.

## Known gap: thin data at launch
Today the database has 38 institutions and 30 cycles but 0 units and 0 timeline events, and few cycle
fields filled. The site will start mostly with "তথ্য আসছে" states and fills as the bot verifies new
notices. Empty states must look intentional and point to the Telegram channel. Admin-side entry or
approval of timeline dates in the dashboard would speed this up; it is a separate dashboard task.

## Rules settled after the builder check (Claude's calls unless marked)
- **Source of a fact.** The user decided bot-verified data goes public automatically, so the site shows
  everything the database lets anon read. Source link order: the event's document if anon can read it →
  the cycle's apply/admit/result URL for that kind of event → the institution's `official_url`, labelled
  "অফিসিয়াল সাইট". Cycle text fields show "যাচাই: <verified_at date>" plus the official site link. An
  event with none of these links is still shown, with "সূত্র: অ্যাডমিন যাচাই করেছেন" (admin_approved only).
- **Changed dates.** Match `changes` where `entity = 'timeline_event'` and `entity_id` = the event id and
  `field` in (`date`, `end_date`); parse `old_value` as an ISO date; if it doesn't parse, show it as text.
- **Eligibility, "আমি যোগ্য", merit formulas.** Nothing writes `eligibility_rules` yet, so v1 hides the
  eligible filter and per-university merit formulas. It shows only the eligibility text, and the generic
  helper calculator. Defining a rules schema is a later bot task.
- **Updates.** v1 includes recent posted channel posts through a new read-only function (migration 0006,
  applied only with the user's approval): posted `new_notice` and `correction` posts only, text and
  posted_at, last 50.
- **Current stage / "open now".** Time is Asia/Dhaka; "today" starts at Dhaka midnight. Per institution,
  use the active cycle with the latest `session`. An application event is open when
  `date ≤ today ≤ end_date`; with no end_date it is "আজ" only on its date. "শেষ দিন" = end_date is today.
- **Where it lives.** Own Vercel project, default `*.vercel.app` domain until the user picks one; canonical
  URL comes from `NEXT_PUBLIC_SITE_URL`. Env: `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`
  (same names as the dashboard), listed in `public-web/.env.example`.

## Visual design
Subject: the Bangladesh admission season seen from a 17–19-year-old's phone: dates, deadlines and
official notices; anxious, time-pressed reading. Primary job: "what's next, and is it real?"

**Memorable thing (the one bold place):** the timeline's date column. Large Bangla numerals in a
serif (Tiro Bangla) form a vertical rail, like dates torn off a wall calendar. Everything else is quiet.

**Palette** (from the subject, the flag's green and red used as meaning, not decoration):
- Ink `#14241D` (text; a green-black, not grey-black)
- Paper `#F6F8F5` (background; cool, not cream) · Surface `#FFFFFF`
- Bottle green `#0B6B4F` (primary actions, "চলছে", links)
- Deadline red `#C8283A` (only for "শেষ দিন" / "আজ" and errors, never decoration)
- Muted `#5B6B63` (secondary text, ≥4.5:1 on paper) · Rule `#DCE3DE` (dividers)
- Dark theme: paper `#0F1714`, surface `#16211C`, ink `#E6EEE9`, green `#3FB48A`, red `#FF6B78`.

**Type:** Noto Sans Bengali for all text (one family, weights 400/600/700); Tiro Bangla only for the
large timeline dates and the countdown number. Scale 14 / 16 (body) / 19 / 24 / 32 / 48 px, line height
1.6 for Bangla body. Sentence case, no all-caps labels, Bangla digits throughout.

**Layout:** single left-aligned column, max 680 px, on every page; a bottom tab bar on phones
(হোম · টাইমলাইন · ভার্সিটি · আমার প্ল্যান · টুলস, 5 items) and the same items as a top bar on wide screens.
```
Timeline row (phone)
 ১০          খুবি · আবেদনের শেষ দিন            [শেষ দিন]
 জানু, শনি   ক–ঘ ইউনিট · সূত্র: অফিসিয়াল নোটিশ ↗
 ─────────────────────────────────────────────────
University page header
 [logo] খুলনা বিশ্ববিদ্যালয় (খুবি)          ☆ সেভ
 আবেদন ●───● প্রবেশপত্র ○ পরীক্ষা ○ ফলাফল ○
```
Lists, not cards, for timeline and universities (rows divided by rules); cards only for the tools.
Motion only in answer to actions (fold/unfold past items, save star). Respect reduced motion.
Icons: lucide, never emoji in the UI.

## Left to the builder
Component structure, data-fetching helpers, exact cache times within the freshness target, `.ics`
format details, image resize library choice (browser-only), PWA caching strategy, test layout.
