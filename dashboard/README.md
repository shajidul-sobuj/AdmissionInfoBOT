# ভর্তি সংবাদ বট — অ্যাডমিন ড্যাশবোর্ড (Admin Dashboard)

বাংলাদেশ বিশ্ববিদ্যালয় ভর্তি সংবাদ টেলিগ্রাম বটের Next.js (App Router) অ্যাডমিন ড্যাশবোর্ড এবং টেলিগ্রাম অ্যাডমিন ওয়েবহুক।

## ১. Vercel-এ ডেপ্লয় করা (Import with Root Directory `dashboard`)

1. [Vercel](https://vercel.com)-এ লগইন করে **Add New → Project** ক্লিক করুন এবং এই GitHub রিপোজিটরিটি ইম্পোর্ট করুন।
2. **Root Directory** ফিল্ডে `dashboard` সিলেক্ট করুন (খুব গুরুত্বপূর্ণ — মূল রিপোটি Python, আর ড্যাশবোর্ডটি `dashboard/` ফোল্ডারে)।
3. Framework Preset হিসেবে **Next.js** অটো-ডিটেক্ট হবে।
4. নিচের **Environment Variables** গুলো বসিয়ে **Deploy** ক্লিক করুন।

## ২. পরিবেশ ভেরিয়েবল (Environment Variables)

সব ভেরিয়েবলের তালিকা [`.env.example`](./.env.example)-এ আছে। কোনো আসল কী কখনোই Git-এ কমিট করবেন না।

| ভেরিয়েবল | কোথায় ব্যবহৃত | বিবরণ |
|---|---|---|
| `NEXT_PUBLIC_SUPABASE_URL` | ব্রাউজার ও সার্ভার | Supabase প্রজেক্ট URL |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | ব্রাউজার ও সার্ভার | Supabase `anon` (`public`) কী — RLS দিয়ে সুরক্ষিত |
| `NEXT_PUBLIC_CHANNEL_USERNAME` | ব্রাউজার ও সার্ভার | টেলিগ্রাম চ্যানেল ইউজারনেম (`@` ছাড়া, যেমন `bd_admission_news`) — পোস্ট লিংকের জন্য |
| `SUPABASE_SERVICE_KEY` | শুধু সার্ভার (`/api/telegram`) | Supabase `service_role` কী — **কখনোই `NEXT_PUBLIC_` দেবেন না** |
| `TELEGRAM_BOT_TOKEN` | শুধু সার্ভার (`/api/telegram`) | BotFather থেকে পাওয়া বট টোকেন — **কখনোই `NEXT_PUBLIC_` দেবেন না** |
| `TELEGRAM_ADMIN_USER_ID` | শুধু সার্ভার (`/api/telegram`) | অ্যাডমিনের সাংখ্যিক Telegram User ID |
| `TELEGRAM_WEBHOOK_SECRET` | শুধু সার্ভার (`/api/telegram`) | শক্ত র‍্যান্ডম সিক্রেট (`[A-Za-z0-9_-]`), যা `setWebhook`-এও দিতে হবে |
| `DASHBOARD_URL` | শুধু সার্ভার (`/api/telegram`) | Vercel-এ ডেপ্লয় করা ড্যাশবোর্ডের পূর্ণ URL (যেমন `https://your-app.vercel.app`) |

## ৩. নিজেকে অ্যাডমিন হিসেবে যোগ করা (Add owner to `admins`)

1. Supabase Dashboard → **Authentication → Users → Add user → Create new user**-এ আপনার ইমেইল ও একটি শক্ত পাসওয়ার্ড দিন এবং **Auto Confirm User** চালু রাখুন।
2. **Authentication → Sign In / Providers**-এ **Allow new users to sign up** বন্ধ করে দিন, যাতে বাইরের কেউ অ্যাকাউন্ট খুলতে না পারে।
3. Supabase **SQL Editor**-এ নিচের SQL চালিয়ে নিজেকে `public.admins` টেবিলে যোগ করুন:

```sql
insert into admins(user_id,email) select id,email from auth.users where email='<owner email>';
```

অ্যাডমিন তালিকায় না থাকা কোনো অ্যাকাউন্ট দিয়ে লগইন করলে ড্যাশবোর্ড **"অনুমতি নেই"** দেখিয়ে স্বয়ংক্রিয়ভাবে সাইন-আউট করে দেবে।

## ৪. Supabase Auth Redirect URL সেট করা

Supabase Dashboard → **Authentication → URL Configuration**-এ গিয়ে:

- **Site URL**: `<DASHBOARD_URL>` (যেমন `https://your-app.vercel.app`)
- **Redirect URLs**-এ যোগ করুন:
  - প্রোডাকশন: `<DASHBOARD_URL>/auth/callback`
  - লোকাল ডেভেলপমেন্ট: `http://localhost:3000/auth/callback`

## ৫. টেলিগ্রাম অ্যাডমিন ওয়েবহুক সেট করা (Telegram webhook)

Vercel-এ ডেপ্লয় ও সব env var সেট হওয়ার পর নিচের কমান্ড চালিয়ে টেলিগ্রাম ওয়েবহুক রেজিস্টার করুন:

```bash
curl "https://api.telegram.org/bot<TOKEN>/setWebhook" \
  --data-urlencode "url=<DASHBOARD_URL>/api/telegram" \
  --data-urlencode "secret_token=<SECRET>" \
  --data-urlencode 'allowed_updates=["message","callback_query"]'
```

> **গুরুত্বপূর্ণ:** ওয়েবহুক সেট করা থাকা অবস্থায় অন্য কোনো প্রসেস বা স্ক্রিপ্ট `getUpdates` কল করতে পারবে না (Telegram একসাথে webhook ও polling সমর্থন করে না)।

সমর্থিত অ্যাডমিন কমান্ড: `/pending`, `/stats`, `/sources`, `/pause`, `/resume` এবং ইনলাইন বাটন `✅ Approve`, `✏️ Edit`, `❌ Reject`।

## ৬. লোকাল ডেভেলপমেন্ট ও যাচাইকরণ (Local dev & checks)

```bash
cd dashboard
npm install
cp .env.example .env.local
# .env.local-এ মানগুলো বসান
npm run dev
```

যাচাইকরণ কমান্ডসমূহ:

```bash
npm run lint
npm run build
npm test
```

## ৭. ভর্তির তারিখ যোগ করা (Entering admission dates)

**প্রতিষ্ঠান** পেজে কোনো সেশনের "ইউনিট ও ইভেন্ট দেখুন" খুলুন।

- **ইউনিট:** "ইউনিট যোগ করুন" দিয়ে কোড (যেমন `A`) ও ঐচ্ছিক বাংলা নাম দিন। কোনো ইউনিটে ইভেন্ট থাকলে সেটি মোছা বা তার কোড বদলানো যায় না (বট কোড দেখে ইউনিট চেনে); বাংলা নাম বদলানো যায়।
- **ইভেন্ট:** "ইভেন্ট যোগ করুন" দিয়ে ধরন, ইউনিট (বা সব ইউনিট), তারিখ, ঐচ্ছিক শেষ তারিখ ও সময়, সংক্ষিপ্ত বিবরণ এবং সূত্র হিসেবে অফিসিয়াল নোটিশ বেছে নিন।
- অ্যাডমিনের যোগ করা বা অনুমোদিত ইভেন্ট `admin_approved` হিসেবে সংরক্ষিত হয় এবং **পাবলিক সাইটে দেখা যায়**। বট যেসব তারিখ পেয়েছে কিন্তু যাচাই হয়নি, সেগুলোর পাশে "অনুমোদন দিন" বোতাম থাকে (তারিখ ছাড়া ইভেন্ট আগে সম্পাদনা করে তারিখ দিন)।
- ফলাফল, মেধা তালিকা, আসন বিন্যাস বা নিবন্ধনের তারিখ বদলানোর পর কোনো নতুন অফিসিয়াল নোটিশে পুরোনো তারিখ থাকলে বট সেটি আলাদা ইভেন্ট হিসেবে যোগ করতে পারে — তখন অতিরিক্তটি মুছে দিন।
- একই সেশনে একই ইউনিট, ধরন ও তারিখের ইভেন্ট দুবার রাখা যায় না; চেষ্টা করলে বাংলায় সতর্কবার্তা দেখাবে।

## ৮. পাবলিক অ্যাপ নিয়ন্ত্রণ (Public app)

- **নোটিশ ও বিজ্ঞাপন** (`/notices`): পপআপ বা পেজের উপরের নোটিশ ও বিজ্ঞাপন, ছবি, লিংক, শুরু ও শেষের সময়।
- **পাবলিক অ্যাপ** (`/public-app`): রক্ষণাবেক্ষণ মোড, হোম পেজের লেখা, কোন অংশ ও টুল দেখাবে, চ্যানেল ও ইমেইল।

দুটোর জন্যই ডেটাবেজে মাইগ্রেশন `0007` লাগে (`alembic upgrade head`)। ছবি জমা হয় Supabase Storage-এর `app-images` বাকেটে।
