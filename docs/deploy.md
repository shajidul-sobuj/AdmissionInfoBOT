# ডেপ্লয় গাইড

তিনটি আলাদা জিনিস অনলাইনে যাবে। ডেটাবেজ (Supabase) তৈরি আছে, মাইগ্রেশন `0007` পর্যন্ত চালানো।

| কী | কোথায় | Root Directory |
|---|---|---|
| পাবলিক অ্যাপ | Vercel | `public-web` |
| অ্যাডমিন ড্যাশবোর্ড | Vercel (আলাদা প্রজেক্ট) | `dashboard` |
| বট | GitHub Actions | লাগে না |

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

বট GitHub Actions-এ প্রতি ৩০ মিনিটে নিজে চলে (`.github/workflows/workers.yml`)। রিপো পাবলিক বলে মিনিটের কোনো সীমা নেই।

- **সিক্রেট:** রিপোর **Settings → Environments → production**-এ আটটি মান থাকে। শুধু `master` ব্রাঞ্চ এগুলো ব্যবহার করতে পারে।
- **হাতে চালানো:** **Actions → Admission Bot Workers → Run workflow**।
- **বন্ধ করা:** একই পাতার `···` মেনু থেকে **Disable workflow**, অথবা ড্যাশবোর্ডের সেটিংস থেকে অটো-পোস্ট থামান।
- **৬০ দিন রিপোতে কোনো কাজ না হলে** GitHub শিডিউল বন্ধ করে দেয়। তখন ওই পাতা থেকেই **Enable workflow** দিন।

Render-এ চালাতে চাইলে [README, ধাপ ৫](../README.md) দেখুন। Render ফ্রি-তে মাসে ৭৫০ ঘণ্টা আর ৫ GB ব্যান্ডউইথ; যেকোনো একটি শেষ হলে সার্ভিস বন্ধ হয়ে যায়।

## ৪. আসল চ্যানেলে যাওয়া

টেস্ট চ্যানেলে ২-৩ দিন ঠিকমতো চললে: বটকে আসল চ্যানেলের Admin করুন (Post Messages অনুমতিসহ), তারপর GitHub-এর `production` environment-এ `TELEGRAM_CHANNEL_ID` বদলান।

## মনে রাখার বিষয়

- **বিজ্ঞাপন থেকে আয়:** Vercel-এর ফ্রি (Hobby) প্ল্যান শুধু অ-বাণিজ্যিক কাজের জন্য। টাকার বিনিময়ে বিজ্ঞাপন দেখানোর আগে [Fair Use Guidelines](https://vercel.com/docs/limits/fair-use-guidelines) দেখুন।
- **রিপো পাবলিক:** কোড আর রান লগ সবাই দেখতে পায়। কোনো কী বা `.env` ফাইল কখনো কমিট করবেন না।
- **পরের আপডেট:** `master`-এ push করলে Vercel-এর দুটি নিজে থেকে নতুন করে ডেপ্লয় হয়, আর বট পরের রানেই নতুন কোড নেয়।
