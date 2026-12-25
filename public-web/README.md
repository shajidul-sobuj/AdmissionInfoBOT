# public-web

"Admission Info Lagbe?": a public, Bangla-first site for Bangladesh university admission students. Home answers "where can I apply?" from group and GPA; the rest shows the bot's verified dates, per-university pages, a calendar, comparison, official notices and channel updates, plus a local-only personal routine and a few planning tools. The look comes from the owner's earlier web app.

It reads Supabase with the **anon key only** (no writes, no service key). Anything personal (GPA, saved universities, units, own deadlines, syllabus progress) stays in the browser's `localStorage` and is never put in a URL or request.

## Prerequisites

- Node.js 22 or newer (CI uses 22; the pass below ran on 24.23.0) and npm
- A Supabase project that the bot writes to, with the public-read RLS policies and migrations applied

## Setup

```bash
cd public-web
cp .env.example .env.local   # fill in the three values below
npm install
```

## Environment variables

Defined in [`.env.example`](./.env.example). All three are public (`NEXT_PUBLIC_*`) and are safe to expose to the browser.

| Variable | Value |
| --- | --- |
| `NEXT_PUBLIC_SUPABASE_URL` | Supabase project URL |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Supabase **anon** key. Never put the service-role key or a database URL here. |
| `NEXT_PUBLIC_SITE_URL` | Public site origin, for example `https://example.vercel.app` (metadata, sitemap, robots) |

## Run, test, build

```bash
npm run dev                 # development server on http://localhost:3000
npm test                    # vitest
npx tsc --noEmit            # typecheck
npm run lint                # eslint
npm run build && npm run start   # production build and server
```

## Structure

```
app/          routes: / (eligibility first), /universities, /u/[slug], /timeline (list and month), /updates,
              /plan ("আমার"), /compare, /circulars, /tools, /about, 404, error
app/ail.css   design tokens and components (light and dark); globals.css maps them to Tailwind names
components/   UI pieces (home/, uni/, plan/, tools/ and shared ones)
lib/          pure modules with vitest tests: data (Supabase reads), catalog (what the views need per
              university), eligibility, dates (Asia/Dhaka), timeline, steps, month, compare, plan, ics...
public/       logos, brand images and the service worker
```

Rules for dates, status labels ("চলছে", "শেষ দিন", "আজ", "শেষ"), source links and plan logic live in `lib/` and are unit tested; pages only render them.

## How data flows

```
bot (collector / analyst / editor / publisher)
  -> Supabase Postgres
  -> RLS: anon may read only the public tables/columns (and one security-definer function for recent posts)
  -> server components call "use cache" data functions in lib/data.ts
  -> cached pages
```

Every data function uses `cacheLife({ stale: 60, revalidate: 300, expire: 3600 })`, so a change in Supabase appears on the site within 10 minutes at most (revalidate 300 s plus the stale window). "Today" is computed per request in Asia/Dhaka and never inside a cached function. If Supabase is unreachable, pages show an error or empty state with a link to the Telegram channel instead of a 500.

### Eligibility rules (owner step)

Home's GPA form, "আমি যোগ্য" and the official merit score need `admission_cycles.eligibility_rules`. The rules are kept in `src/admission_bot/registry/eligibility_2026_27.json`; `docs/eligibility-review-2026-27.md` lists them for checking. Load them from the repository root with `uv run admission-bot import-eligibility` (dry run) and then `--apply`. Without rules the site still works: it hides the form and shows the official text.

### Migration 0006 (owner step)

Channel posts on `/updates` come from the `public_recent_posts()` function created by Alembic migration `0006_public_posts`. Until `alembic upgrade head` (or `uv run admission-bot init-db`) is run against the Supabase database, `/updates` shows its empty state. Applying the migration is the owner's decision and action; the web app does not do it.

## Deploy to Vercel (new project, done by the owner)

This guide does not mean anything is deployed. Create a **new** Vercel project; do not reuse the `dashboard` one.

1. In Vercel choose **Add New > Project** and import this GitHub repository.
2. Set **Root Directory** to `public-web`. Framework preset: Next.js (auto-detected). Leave build and install commands at their defaults.
3. Under **Environment Variables** add, for Production (and Preview if wanted):
   - `NEXT_PUBLIC_SUPABASE_URL`
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY` (anon key only)
   - `NEXT_PUBLIC_SITE_URL` (the final site origin; set it after the first deploy gives you the domain, then redeploy)
4. Make sure migration 0006 is applied to Supabase if you want `/updates` to show posts (see above).
5. Deploy, then open the site and check `/`, `/timeline`, `/universities` and `/updates` show data. Because of the cache, a fresh database change can take up to 10 minutes to appear.
