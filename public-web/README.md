# public-web

Public, Bangla-first student site for the admission bot's verified data. Reads Supabase with the anon key only; personal plan data stays in the browser.

## Setup

```bash
cp .env.example .env.local   # fill in the three NEXT_PUBLIC_* values
npm install
```

## Run

```bash
npm run dev      # development server
npm run build    # production build
npm run lint
npm test
```
