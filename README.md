# Admission Info Bot (ভর্তি সংবাদ বট)

বাংলাদেশের বিশ্ববিদ্যালয়, মেডিকেল/ডেন্টাল, প্রকৌশল, কৃষি গুচ্ছ, জাতীয় বিশ্ববিদ্যালয় ও অন্যান্য ভর্তি বিজ্ঞপ্তি স্বয়ংক্রিয়ভাবে সংগ্রহ, এআই দিয়ে বিশ্লেষণ, যাচাই এবং টেলিগ্রাম চ্যানেলে বাংলায় প্রকাশ করার বট (Python 3.12, `uv`, SQLAlchemy, Gemini + Groq ফ্রি টিয়ার, Supabase, GitHub Actions)।

> [!CAUTION]
> **`ADMISSION_BOT_FAKE` কখনোই প্রোডাকশনে (বা GitHub Actions-এ) সেট করবেন না।**
> `ADMISSION_BOT_FAKE=1` শুধুমাত্র লোকাল/CI ইউনিট টেস্টের জন্য — এটি চালু থাকলে Collector কোনো ওয়েবসাইট থেকে নোটিশ সংগ্রহ করে না, Analyst ডামি ফলাফল দেয় এবং Publisher টেলিগ্রামে কোনো মেসেজ পাঠায় না।

ছাত্রদের জন্য পাবলিক ওয়েবসাইট (Next.js): [`public-web/README.md`](public-web/README.md) দেখুন।

---

## কীভাবে কাজ করে (আর্কিটেকচার)

পাঁচটি স্বাধীন ব্যাচ ওয়ার্কার ডাটাবেস কিউয়ের মাধ্যমে ধাপে ধাপে চলে (`run-all`):

1. **Collector** — অফিসিয়াল সাইট (Tier 1) ও সংবাদমাধ্যম (Tier 2) থেকে নতুন নোটিশ/PDF সংগ্রহ করে।
2. **Analyst** — Gemini (প্রাইমারি, স্ক্যানড PDF-সহ) ও Groq (টেক্সট ফলব্যাক) দিয়ে তারিখ/তথ্য বের করে, evidence check ও validation চালায় এবং Tier 2 হলে অফিসিয়াল লিংক দিয়ে কনফার্ম করার চেষ্টা করে।
3. **Editor** — যাচাইকৃত তারিখ থেকে `TimelineEvent`/`Unit` আপডেট করে, ডুপ্লিকেট বাদ দেয়, অগ্রাধিকার (urgent / normal / low) ঠিক করে এবং বাংলা HTML পোস্ট তৈরি করে।
4. **Reminder** — আগামী ২৪ ঘণ্টার যাচাইকৃত ইভেন্টের রিমাইন্ডার, রাত ৮টার (Asia/Dhaka) দৈনিক ডাইজেস্ট, ২ ঘণ্টা পর জরুরি অনুমোদনের রি-অ্যালার্ট এবং ৭ দিন বা তারিখ পার হওয়া পেন্ডিং পোস্টের expiry চালায়।
5. **Publisher** — নির্ধারিত পোস্ট চ্যানেলে পাঠায় (ঘণ্টায় সর্বোচ্চ `POSTS_PER_HOUR=8` টি), অ্যাডমিন অ্যালার্ট ও অনুমোদনের বাটন (`✅ Approve` / `✏️ Edit` / `❌ Reject`) অ্যাডমিনের কাছে পাঠায়।

---

## হাইব্রিড অ্যাপ্রুভাল নিয়ম (যাচাই ছাড়া অটো-পোস্ট নয়)

একটি নোটিশ কেবল তখনই **অটো-পাবলিশ** হয় যখন সব শর্ত পূরণ হয়:
- উৎস **Tier 1 অফিসিয়াল** (`*.ac.bd`, `*.gov.bd`, নিবন্ধিত পোর্টাল) অথবা **Tier 1 পেজ থেকে কনফার্মড** Tier 2।
- স্ক্যানড PDF নয় (স্ক্যানড PDF সবসময় অ্যাডমিন অনুমোদনে যায়)।
- প্রতিটি তারিখের verbatim evidence মূল ডকুমেন্টে মিলেছে এবং তারিখটি বৈধ (পুরনো বা অবাস্তব দূরের নয়)।
- কোনো অযাচাইকৃত লিংক বা সন্দেহজনক টেক্সট (ইউআরএল/ডোমেইন/`@handle`/ফোন নম্বর) নেই, অন্তত একটি যাচাইকৃত ফ্যাক্ট আছে।
- কনফিডেন্স `>= 0.8`, ডুপ্লিকেট নয়, বট `paused` নয় এবং সোর্সের প্রথম রান (`baseline`) নয়।

বাকি সব পোস্ট `pending_approval` অবস্থায় থাকে এবং অ্যাডমিনের টেলিগ্রামে পাঠানো হয়। **অননুমোদিত কোনো পোস্ট কখনোই স্বয়ংক্রিয়ভাবে চ্যানেলে প্রকাশিত হয় না।**
- **ফি, যোগ্যতা ও পরীক্ষার ধরন (fee / eligibility / exam pattern)** পরিবর্তন সবসময় `Change(status="pending")` থাকে।
- **প্রথম রান (silent baseline):** কোনো সোর্সের প্রথম রানে প্রোফাইল আপডেট হয়, কিন্তু কোনো পোস্ট তৈরি হয় না।
- **নিম্ন অগ্রাধিকার (low priority, যেমন private বিশ্ববিদ্যালয়):** রাত ৮টায় (`DIGEST_HOUR=20`, `Asia/Dhaka`) একটি দৈনিক ডাইজেস্ট পোস্টে একসাথে যায়।

---

## সেটআপ গাইড (Owner Steps)

### ১. টেলিগ্রাম বট ও চ্যানেল তৈরি
1. টেলিগ্রামে `@BotFather` থেকে নতুন বট বানিয়ে `TELEGRAM_BOT_TOKEN` নিন।
2. প্রথমে একটি **প্রাইভেট টেস্ট চ্যানেল** তৈরি করুন (লাইভ চ্যানেলে যাওয়ার আগে ২–৩ দিন পরীক্ষা করার জন্য)।
3. আপনার বটকে সেই চ্যানেলের **Admin** করুন (Post Messages অনুমতিসহ)।
4. `TELEGRAM_CHANNEL_ID` সেট করুন: পাবলিক চ্যানেলের জন্য `@channel_username` অথবা প্রাইভেট চ্যানেলের জন্য নিউমেরিক আইডি `-100xxxxxxxxxx` (`t.me/...` লিংক নয়)।
5. আপনার নিজের টেলিগ্রাম ইউজার আইডি (যেমন `@userinfobot` থেকে) `TELEGRAM_ADMIN_USER_ID`-এ বসান।

### ২. ফ্রি এআই এপিআই কী (Gemini + Groq)
- **Gemini (প্রাইমারি, স্ক্যানড PDF পড়তে পারে):** [Google AI Studio](https://aistudio.google.com/) থেকে ফ্রি API key নিয়ে `GEMINI_API_KEY` দিন।
- **Groq (টেক্সট ফলব্যাক):** [Groq Console](https://console.groq.com/) থেকে ফ্রি API key নিয়ে `GROQ_API_KEY` দিন।

### ৩. Supabase প্রজেক্ট ও স্টোরেজ
1. আপনার Supabase অ্যাকাউন্টে নতুন প্রজেক্ট তৈরি করুন (ফ্রি প্ল্যানে সর্বোচ্চ ২টি অ্যাক্টিভ প্রজেক্ট)।
2. **Database URL:** Project Settings → Database → Connection string থেকে **Session pooler** URI (IPv4) নিয়ে `DATABASE_URL`-এ দিন। *(গুরুত্বপূর্ণ: Supabase-এর Direct connection URI শুধু IPv6-এ কাজ করে এবং GitHub Actions থেকে কানেক্ট হয় না — তাই সবসময় **Session pooler** URI ব্যবহার করুন।)*
3. **Storage & Service Key:** Project Settings → API থেকে `SUPABASE_URL` এবং `service_role` কী (`SUPABASE_SERVICE_KEY`, শুধু সার্ভার/GitHub Secrets-এ ব্যবহার হবে; কখনো ব্রাউজার বা কোডে নয়) নিন।
4. Storage-এ `documents` নামে একটি প্রাইভেট বাকেট তৈরি করুন (`STORAGE_BUCKET=documents`)।

### ৪. First run (প্রথমবার চালু করার ধাপ)
`.env.example` কপি করে `.env` বানান (`.env` গিটইগনোর করা আছে; **কখনো `.env.example`-এ আসল কী বসিয়ে কমিট করবেন না**):

```bash
cp .env.example .env
# এরপর .env ফাইলে আপনার কীগুলো বসান
uv sync

# ১) ডাটাবেস টেবিল তৈরি
uv run admission-bot init-db

# ২) প্রতিষ্ঠান ও সোর্স সিড করা
uv run admission-bot seed

# ৩) যেসব প্রতিষ্ঠানের বর্তমান ভর্তি সেশন খোলা আছে, সেগুলোর অ্যাক্টিভ সাইকেল যোগ করুন
uv run admission-bot cycle add du 2026-27 --activate
uv run admission-bot cycle add nu 2026-27 --activate
uv run admission-bot cycle add medical 2026-27 --activate
# (অন্যান্য প্রতিষ্ঠানের জন্য একইভাবে cycle add <slug> <session> --activate চালান)

# ৪) প্রথম ড্রাই-রান পরীক্ষা
uv run admission-bot run-all --dry-run
```

### ৫. Render-এ হোস্টিং (বিকল্প)
বট একটি ফ্রি Render web service হিসেবে চলে (`render.yaml`)। Render-এর ডিস্কে কিছু রাখা হয় না, সব ডেটা Supabase-এ। বাইরের ফ্রি শিডিউলার **cron-job.org** দুটি কাজ করে:
- প্রতি ১০ মিনিটে `GET https://<service>.onrender.com/healthz`: ফ্রি সার্ভিস ঘুমিয়ে পড়ে না (১৫ মিনিট কোনো রিকোয়েস্ট না এলে Render সেটি বন্ধ করে দেয়)।
- প্রতি ৩০ মিনিটে `POST https://<service>.onrender.com/run`, হেডার `Authorization: Bearer <RUN_SECRET>`: একটি পূর্ণ ওয়ার্কার সাইকেল ব্যাকগ্রাউন্ডে শুরু হয় (`202`)। আগেরটা চলতে থাকলে `409`।

ধাপ:
1. Render ড্যাশবোর্ড → **New → Blueprint** → এই রিপো বেছে নিন। `render.yaml` থেকে `admission-bot` সার্ভিস তৈরি হবে।
2. চাওয়া হলে সিক্রেটগুলো বসান: `DATABASE_URL` (Supabase-এর session pooler, পোর্ট `5432`), `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHANNEL_ID`, `TELEGRAM_ADMIN_USER_ID`, `GEMINI_API_KEY`, `GROQ_API_KEY`, `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`। `RUN_SECRET` Render নিজেই বানায়; সার্ভিসের **Environment** পাতা থেকে কপি করুন।
3. cron-job.org-এ উপরের দুটি জব বানান (`/run` জবে Request method `POST` আর হেডারে `Authorization: Bearer <RUN_SECRET>`)।

> [!NOTE]
> **ফ্রি সীমা:** Render ফ্রি-তে প্রতি workspace মাসে ৭৫০ instance-ঘণ্টা; একটি সার্ভিস সারাদিন জেগে থাকলে ~৭৪৪ ঘণ্টা লাগে, তাই একই workspace-এ অন্য ফ্রি সার্ভিস রাখবেন না। ঘণ্টা শেষ হলে মাসের বাকি সময় সার্ভিস বন্ধ থাকবে।

ডাটাবেসের `settings` টেবিলে একটি লিজ (৪৫ মিনিটে নিজে থেকে মেয়াদ শেষ) থাকায় একসাথে দুটি সাইকেল চলে না: Render-এর রান আর হাতে চালানো `run-all`/`loop` বা GitHub রান কখনো ওভারল্যাপ করে না। কোনো সাইকেল ৪০ মিনিটের বেশি আটকে থাকলে `/healthz` `503` দেয়, তখন Render সার্ভিস রিস্টার্ট করে। cron-job.org-এ জব ফেল করলে ইমেইল নোটিফিকেশন চালু রাখুন। Cleanup প্রতিদিন পুরোনো `worker_runs` লগ মুছে দেয় (সফল রান ৩০ দিন পর, ব্যর্থ রান ৯০ দিন পর)।

#### GitHub Actions (বট এখন এখানেই চলে)
`.github/workflows/workers.yml` প্রতি ৩০ মিনিটে বট চালায়; হাতে চালাতে **Actions → Admission Bot Workers → Run workflow**। রিপো পাবলিক বলে মিনিটের সীমা নেই।

GitHub রিপোজিটরির **Settings → Environments**-এ `production` নামে একটি Environment বানান, **Deployment branches**-এ শুধু ডিফল্ট ব্রাঞ্চ (`master`) রাখুন, তারপর সেই Environment-এর **Environment secrets**-এ নিচের সিক্রেটগুলো যোগ করুন (রিপোজিটরি-লেভেল Secrets-এ নয়):
- `DATABASE_URL`
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHANNEL_ID`
- `TELEGRAM_ADMIN_USER_ID`
- `GEMINI_API_KEY`
- `GROQ_API_KEY`
- `SUPABASE_URL`
- `SUPABASE_SERVICE_KEY`

ঐচ্ছিক **Variables** (না দিলে ডিফল্ট নেবে): `STORAGE_BUCKET` (`documents`), `LLM_MAX_CALLS_PER_RUN` (`15`), `POSTS_PER_HOUR` (`8`)।

---

## CLI কমান্ডসমূহ

```bash
# ডাটাবেস মাইগ্রেশন (alembic upgrade head)
uv run admission-bot init-db

# প্রতিষ্ঠান ও সোর্স রেজিস্ট্রি সিড করা (পুনরায় চালানো নিরাপদ)
uv run admission-bot seed

# নতুন ভর্তি সাইকেল যোগ ও সক্রিয় করা
uv run admission-bot cycle add du 2026-27 --activate

# পেন্ডিং অনুমোদন দেখা, অনুমোদন বা বাতিল করা (স্টপগ্যাপ অ্যাডমিন CLI)
uv run admission-bot pending
uv run admission-bot approve <post_id>
uv run admission-bot reject <post_id>

# সব অ্যাক্টিভ সোর্স ঠিকমতো ফেচ হচ্ছে কি না পরীক্ষা (কোনোটি ফেল করলে exit 1)
uv run admission-bot check-sources

# ৫টি ওয়ার্কার একসাথে চালানো (dry-run দিলে টেলিগ্রামে না পাঠিয়ে প্রিন্ট করবে)
uv run admission-bot run-all
uv run admission-bot run-all --dry-run

# নির্দিষ্ট একটি ওয়ার্কার চালানো (collector | analyst | editor | reminder | publisher)
uv run admission-bot run collector
uv run admission-bot run publisher --dry-run

# Render-এর মতো ওয়েব হোস্টে চালানো: GET /healthz আর POST /run (Bearer RUN_SECRET), পোর্ট $PORT
uv run admission-bot serve

# VPS-এ লুপ মোডে চালানো (ডিফল্ট প্রতি ১৮০০ সেকেন্ড = ৩০ মিনিট)
uv run admission-bot loop --interval 1800
```

ডেভেলপমেন্ট চেক:
```bash
uv run ruff check .
uv run pytest -q
```

---

## TODO (Owner Keys Required — Steps 6–7)

- [ ] **Live Gemini dry-run & eval (`docs/extraction-eval.md`):** `.env`-এ আসল `GEMINI_API_KEY` বসিয়ে `uv run admission-bot run-all --dry-run` চালান এবং `docs/extraction-eval.md`-এর ২০টি নোটিশে ≥ ৯০% তারিখ নির্ভুলতা ও ০টি ভুল অটো-পাবলিশ যাচাই করুন।
- [ ] **Step 6 — Supabase Postgres ও RLS যাচাই:** আসল Supabase `DATABASE_URL` দিয়ে `uv run admission-bot init-db` (`alembic upgrade head`, exit 0) ও `uv run admission-bot seed` চালান; Supabase `anon` key দিয়ে নিশ্চিত করুন যে `posts`, `extractions`, `sources`, `worker_runs`, `settings` টেবিলগুলো পাবলিকলি পড়া যাচ্ছে না (RLS কার্যকর)।
- [ ] **Step 7 — প্রাইভেট টেস্ট চ্যানেলে ২–৩ দিন E2E পরীক্ষা:** `TELEGRAM_CHANNEL_ID` হিসেবে প্রথমে প্রাইভেট টেস্ট চ্যানেল দিন, একাধিক রানে কোনো ডুপ্লিকেট পোস্ট হচ্ছে না এবং অনুমোদন/রিমাইন্ডার/ডাইজেস্ট ঠিকমতো কাজ করছে তা নিশ্চিত হলে লাইভ চ্যানেলে সুইচ করুন।
