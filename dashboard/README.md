# ভর্তি সংবাদ বট — অ্যাডমিন ড্যাশবোর্ড (Admin Dashboard)

বাংলাদেশ বিশ্ববিদ্যালয় ভর্তি সংবাদ টেলিগ্রাম বটের Next.js (App Router) অ্যাডমিন ড্যাশবোর্ড।

## লোকাল সেটআপ (Local setup)

```bash
cd dashboard
npm install
cp .env.example .env.local
```

`.env.local` ফাইলে আপনার Supabase প্রজেক্টের মানগুলো বসান। ব্রাউজারে শুধুমাত্র `NEXT_PUBLIC_SUPABASE_URL` এবং `NEXT_PUBLIC_SUPABASE_ANON_KEY` ব্যবহৃত হয়; `SUPABASE_SERVICE_KEY` ও `TELEGRAM_BOT_TOKEN` কখনোই `NEXT_PUBLIC_` দিয়ে প্রিফিক্স করবেন না বা ক্লায়েন্ট কোডে ইমপোর্ট করবেন না।

ডেভ সার্ভার চালাতে:

```bash
npm run dev
```

## Supabase Auth Redirect URL সেট করা

Supabase Dashboard → **Authentication → URL Configuration → Redirect URLs**-এ নিচের URL-গুলো যোগ করুন:

- লোকাল ডেভেলপমেন্টের জন্য: `http://localhost:3000/auth/callback`
- প্রোডাকশনের জন্য: `<DASHBOARD_URL>/auth/callback`

## নিজেকে অ্যাডমিন হিসেবে যোগ করা (Add owner as admin)

লগইন ইমেইল + পাসওয়ার্ড দিয়ে হয় (কোনো ইমেইল পাঠানো হয় না, তাই Supabase-এর ইমেইল লিমিট লাগে না)। Supabase Dashboard → **Authentication → Users → Add user → Create new user**-এ আপনার ইমেইল ও একটি শক্ত পাসওয়ার্ড দিন এবং **Auto Confirm User** চালু রাখুন। Authentication → Sign In / Providers-এ **Allow new users to sign up** বন্ধ করে দিন, যাতে অন্য কেউ অ্যাকাউন্ট খুলতে না পারে।

এরপর Supabase **SQL Editor**-এ নিচের SQL চালিয়ে নিজেকে `public.admins` টেবিলে যোগ করুন:

```sql
insert into admins(user_id,email) select id,email from auth.users where email='<owner email>';
```

অ্যাডমিন তালিকায় না থাকা কোনো ইমেইল দিয়ে লগইন করলে ড্যাশবোর্ড **"অনুমতি নেই"** দেখিয়ে স্বয়ংক্রিয়ভাবে সাইন-আউট করে দেবে।

## যাচাইকরণ (Checks)

```bash
npm run lint
npm run build
```
