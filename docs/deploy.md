# ডেপ্লয় গাইড

তিনটি আলাদা জিনিস অনলাইনে যাবে। ডেটাবেজ (Supabase) তৈরি আছে, মাইগ্রেশন `0007` পর্যন্ত চালানো।

| কী | কোথায় | Root Directory |
|---|---|---|
| পাবলিক অ্যাপ | Vercel | `public-web` |
| অ্যাডমিন ড্যাশবোর্ড | Vercel (আলাদা প্রজেক্ট) | `dashboard` |
| বট | Render + cron-job.org | রিপোর মূল ফোল্ডার |

মানগুলো আপনার কম্পিউটারের `.env`, `dashboard/.env.local` আর `public-web/.env.local` ফাইলে আছে। এগুলো কাউকে পাঠাবেন না, Git-এও দেবেন না।

## ১. পাবলিক অ্যাপ

1. Vercel → **Add New → Project** → `AdmissionInfoBOT` রিপো → **Import**।
2. **Root Directory**: `public-web`। Framework নিজে থেকেই Next.js হবে।
3. **Environment Variables**: `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` (শুধু anon কী), `NEXT_PUBLIC_SITE_URL` (সাইটের ঠিকানা, শেষে `/` ছাড়া)।
4. **Deploy**। Vercel অন্য ঠিকানা দিলে `NEXT_PUBLIC_SITE_URL` বদলে **Redeploy** করুন।
5. ফোনে খুলে Home, Varsity, Calendar, Updates আর Study planner-এর ডাউনলোড দেখুন।

পুরোনো ঠিকানা রাখতে চাইলে আগে নতুন অ্যাপ পরীক্ষা করুন, তারপর Vercel-এর **Settings → Domains** থেকে পুরোনো প্রজেক্টের ডোমেইন সরিয়ে নতুন প্রজেক্টে দিন, `NEXT_PUBLIC_SITE_URL` বদলে Redeploy করুন।

## ২. অ্যাডমিন ড্যাশবোর্ড

1. একই রিপো আবার **Import** করুন, **Root Directory**: `dashboard`।
2. **Environment Variables**: `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, `NEXT_PUBLIC_CHANNEL_USERNAME`, `SUPABASE_SERVICE_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_ADMIN_USER_ID`, `TELEGRAM_WEBHOOK_SECRET`, `DASHBOARD_URL`। গোপন কীগুলোর নামে কখনো `NEXT_PUBLIC_` যোগ করবেন না।
3. **Deploy**। এরপর `DASHBOARD_URL`-এ আসল ঠিকানা দিয়ে **Redeploy** করুন।
4. Supabase → **Authentication → URL Configuration**: Site URL-এ ড্যাশবোর্ডের ঠিকানা, Redirect URLs-এ `<ঠিকানা>/auth/callback`।
5. লগইন করে "নোটিশ ও বিজ্ঞাপন" আর "পাবলিক অ্যাপ" খুলুন।
6. টেলিগ্রাম থেকে Approve/Reject চাইলে webhook সেট করুন: [ড্যাশবোর্ড README, ধাপ ৫](../dashboard/README.md)।

## ৩. বট

1. Render → **New → Blueprint** → এই রিপো। `render.yaml` থেকে `admission-bot` সার্ভিস তৈরি হবে।
2. আটটি মান দিন: `DATABASE_URL` (Session pooler, পোর্ট 5432), `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHANNEL_ID`, `TELEGRAM_ADMIN_USER_ID`, `GEMINI_API_KEY`, `GROQ_API_KEY`, `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`।
3. প্রথমে `TELEGRAM_CHANNEL_ID`-তে টেস্ট চ্যানেলই রাখুন।
4. ডেপ্লয় শেষে `https://<service>.onrender.com/healthz` খুলে দেখুন সাড়া দেয় কি না।
5. Render-এর **Environment** পাতা থেকে `RUN_SECRET` কপি করুন।
6. cron-job.org-এ দুটি জব বানান:

| জব | ঠিকানা | কতক্ষণ পরপর | Method |
|---|---|---|---|
| জাগিয়ে রাখা | `https://<service>.onrender.com/healthz` | ১০ মিনিট | GET |
| বট চালানো | `https://<service>.onrender.com/run` | ৩০ মিনিট | POST, হেডার `Authorization: Bearer <RUN_SECRET>` |

## ৪. আসল চ্যানেলে যাওয়া

টেস্ট চ্যানেলে ২-৩ দিন ঠিকমতো চললে: বটকে আসল চ্যানেলের Admin করুন (Post Messages অনুমতিসহ), তারপর Render-এ `TELEGRAM_CHANNEL_ID` বদলান।

## মনে রাখার বিষয়

- **বিজ্ঞাপন থেকে আয়:** Vercel-এর ফ্রি (Hobby) প্ল্যান শুধু অ-বাণিজ্যিক কাজের জন্য। টাকার বিনিময়ে বিজ্ঞাপন দেখানোর আগে [Fair Use Guidelines](https://vercel.com/docs/limits/fair-use-guidelines) দেখুন।
- **Render ফ্রি:** মাসে ৭৫০ ঘণ্টা, একটি সার্ভিসেই প্রায় সবটা লাগে। একই workspace-এ আর কোনো ফ্রি সার্ভিস রাখবেন না।
- **পরের আপডেট:** `master`-এ push করলে তিনটিই নিজে থেকে নতুন করে ডেপ্লয় হয়।
