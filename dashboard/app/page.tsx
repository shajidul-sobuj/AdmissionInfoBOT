import { Suspense } from "react";
import { redirect } from "next/navigation";
import { createClient } from "@/lib/supabase/server";

async function AuthenticatedHome() {
  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    redirect("/login");
  }

  const { data: isAdmin, error: adminError } = await supabase.rpc("is_admin");
  if (adminError || isAdmin !== true) {
    redirect("/login?error=unauthorized");
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <span className="inline-flex items-center rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-medium text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300">
            লগইন সক্রিয় (Admin)
          </span>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-zinc-950 dark:text-zinc-50">
            ভর্তি সংবাদ বট — অ্যাডমিন ড্যাশবোর্ড
          </h1>
          <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
            সাইন-ইন করা হয়েছে:{" "}
            <span className="font-mono text-xs text-zinc-900 dark:text-zinc-200">
              {user.email ?? user.id}
            </span>
          </p>
        </div>

        <form action="/auth/signout" method="post">
          <button
            type="submit"
            className="inline-flex items-center justify-center rounded-xl border border-zinc-300 bg-white px-4 py-2 text-sm font-medium text-zinc-800 transition hover:bg-zinc-100 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-100 dark:hover:bg-zinc-800"
          >
            লগআউট (Sign out)
          </button>
        </form>
      </div>

      <div className="rounded-xl border border-zinc-200 bg-zinc-50 p-4 text-sm text-zinc-700 dark:border-zinc-800 dark:bg-zinc-950/60 dark:text-zinc-300">
        <p className="font-medium text-zinc-900 dark:text-zinc-100">
          অথেনটিকেশন প্রস্তুত
        </p>
        <p className="mt-1">
          Supabase ম্যাজিক লিংক লগইন এবং অ্যাডমিন যাচাইকরণ (
          <code className="rounded bg-zinc-200/70 px-1 py-0.5 font-mono text-xs dark:bg-zinc-800">
            public.is_admin()
          </code>
          ) চালু আছে। ওভারভিউ ও ম্যানেজমেন্ট পেজগুলো পরবর্তী ধাপে যুক্ত হবে।
        </p>
      </div>
    </div>
  );
}

export default function HomePage() {
  return (
    <div className="flex min-h-full flex-1 items-start justify-center px-4 py-10 sm:py-16">
      <main className="w-full max-w-3xl rounded-2xl border border-zinc-200 bg-white p-6 shadow-xs sm:p-8 dark:border-zinc-800 dark:bg-zinc-900">
        <Suspense
          fallback={
            <div className="space-y-4">
              <div className="h-6 w-32 animate-pulse rounded bg-zinc-200 dark:bg-zinc-800" />
              <div className="h-8 w-72 animate-pulse rounded bg-zinc-200 dark:bg-zinc-800" />
              <div className="h-24 animate-pulse rounded-xl bg-zinc-100 dark:bg-zinc-800/70" />
            </div>
          }
        >
          <AuthenticatedHome />
        </Suspense>
      </main>
    </div>
  );
}
