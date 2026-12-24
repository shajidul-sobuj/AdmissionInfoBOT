# Coverage expansion: every Bangladesh admission that holds a test

For Antigravity. Work in `src/admission_bot/registry/seed.yaml` only, plus tests if seeding logic changes.
Make one commit per group (C1–C5), log each in `docs/handoff/LOG.md`, never push.
`uv run pytest -q` and `uv run ruff check .` must stay green.

## Goal
Add an `institutions` entry and at least one working `sources` entry for every institution below.
The current seed has 19 institutions and 15 sources. Keep every existing entry and its slug (live data uses the slugs).

## Rules for every entry
- **Official only.** `official_url` and every source URL must be on the institution's own domain, or on its official
  admission portal (`*.ac.bd`, `*.edu.bd`, `*.gov.bd`, the cluster's own portal, or `*.teletalk.com.bd`).
  News sites are not allowed in this task.
- **Verify before adding.** Fetch each source URL with
  `uv run admission-bot check-sources` (or a one-off httpx GET with the bot's User-Agent).
  - It must return 200 and contain notice links.
  - If a site blocks bots (403) or needs JavaScript (0 links), still add the institution but leave its source
    `enabled: false`, and list it under "Needs JS / blocked" in LOG.md.
- **Source kind:** use the most stable notice listing. `pdf_list`/`html` with a `parser_config` link selector is
  for a notice page, `rss` for a feed, and `page_watch` for a single admission page that changes.
  Copy the shape of the existing entries.
- **Tier:** every source is `tier: 1`.
- **Institution fields:**
  - `slug`: short, lowercase, unique.
  - `name_bn`, `name_en`, `short`.
  - `category`: one of the existing values (public | gst | engineering | agri | medical | nu | private | college | other).
  - `aliases`: Bangla and English spellings, plus common abbreviations.
  - `confirm_hosts`: the official domains.
  - `popularity_tier`: 1 = very popular, 3 = small.
- **Clusters:** a cluster (GST, Agri, CKRUET) is ONE admission institution with its own portal. Also add each member
  university as its own institution, because each one posts its own notices (merit lists, admission dates).
  Add each member's `aliases` so the Analyst maps its notices correctly.
- Do not invent URLs. If you cannot verify a domain, skip the entry and list it in LOG.md.

## Groups
- **C1. General public universities** (not in GST): DU, RU, CU, JU, JnU, KU, SUST, IU, BUP, plus the rest of the
  public universities that hold their own admission test. Fill in what's missing, e.g. Begum Rokeya, Comilla,
  Jatiya Kabi Kazi Nazrul Islam, Noakhali, Mawlana Bhashani, Patuakhali, Bangabandhu Sheikh Mujibur Rahman
  Science & Technology, and others. Check whether each one runs its own test or is in GST this session. GST members
  go in C2.
- **C2. GST cluster**: the cluster portal plus every member university's notice page.
- **C3. Engineering**:
  - BUET;
  - CKRUET (CUET, KUET, RUET), the cluster plus each member;
  - IUT, BUTEX, MIST and any other engineering or technology university with its own test.
- **C4. Agriculture cluster plus members**, and **Medical / Dental**:
  - DGHS and DGME (MBBS, BDS);
  - AFMC;
  - nursing (BNMC).
- **C5. Private universities that hold an admission test**, e.g. NSU, BRAC, IUB, AIUB, EWU, AUST, ULAB, DIU,
  UIU and others. Use each one's admission notice page. Their sessions are named like "Spring 2027", so in LOG.md
  list for each one the session label it uses.

## Done means
- Every new source either passes `check-sources` or is `enabled: false` with a reason in LOG.md.
- `uv run pytest -q` is green.
- LOG.md has a table with slug, category, source URL, status (OK / JS / blocked / skipped), and links found.

Do not touch: the Analyst, the Editor or the Publisher code, the unsafe-text filter, or gate rules.
