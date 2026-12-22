"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { safeNextPath } from "@/lib/auth";
import { createClient } from "@/lib/supabase/client";

type LoginFormProps = {
  initialError?: string;
  nextPath?: string;
};

function getErrorCopy(code?: string): { title: string; detail: string } | null {
  switch (code) {
    case "unauthorized":
      return {
        title: "অনুমতি নেই",
        detail:
          "এই ইমেইলটি অ্যাডমিন তালিকায় নেই। অনুমোদিত ইমেইল দিয়ে আবার চেষ্টা করুন।",
      };
    case "auth":
      return {
        title: "লগইন ব্যর্থ হয়েছে",
        detail:
          "সেশন অবৈধ বা মেয়াদোত্তীর্ণ হয়েছে। আবার লগইন করুন।",
      };
    case "config":
      return {
        title: "কনফিগারেশন অসম্পূর্ণ",
        detail:
          "NEXT_PUBLIC_SUPABASE_URL বা NEXT_PUBLIC_SUPABASE_ANON_KEY সেট করা হয়নি।",
      };
    default:
      return null;
  }
}

export function LoginForm({ initialError, nextPath }: LoginFormProps) {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const bannerError = getErrorCopy(initialError);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = email.trim().toLowerCase();
    if (!trimmed || !password) {
      return;
    }

    setSubmitting(true);
    setErrorMessage(null);

    try {
      const supabase = createClient();
      const { error } = await supabase.auth.signInWithPassword({
        email: trimmed,
        password,
      });
      if (error) {
        setErrorMessage("ইমেইল বা পাসওয়ার্ড ভুল।");
        return;
      }
      // The proxy re-checks is_admin() on the next request and signs out non-admins.
      router.replace(safeNextPath(nextPath));
      router.refresh();
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "লগইন করতে সমস্যা হয়েছে।",
      );
    } finally {
      setPassword("");
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-5">
      {bannerError && (
        <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900 dark:border-red-900/60 dark:bg-red-950/50 dark:text-red-200">
          <p className="font-semibold">{bannerError.title}</p>
          <p className="mt-1 text-red-800/90 dark:text-red-200/80">{bannerError.detail}</p>
        </div>
      )}

      {errorMessage && (
        <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900 dark:border-red-900/60 dark:bg-red-950/50 dark:text-red-200">
          <p className="font-semibold">ত্রুটি হয়েছে</p>
          <p className="mt-1 break-words">{errorMessage}</p>
        </div>
      )}

      <form method="post" onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label htmlFor="email" className="block text-sm font-medium text-zinc-800 dark:text-zinc-200">
            অ্যাডমিন ইমেইল <span className="text-zinc-500">(Admin email)</span>
          </label>
          <input
            id="email"
            name="email"
            type="email"
            required
            autoComplete="username"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            disabled={submitting}
            className="mt-1.5 block w-full rounded-xl border border-zinc-300 bg-white px-3.5 py-2.5 text-sm text-zinc-950 shadow-xs outline-none transition focus:border-zinc-900 focus:ring-2 focus:ring-zinc-900/10 disabled:opacity-60 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-50 dark:focus:border-zinc-300 dark:focus:ring-zinc-300/15"
          />
        </div>
        <div>
          <label htmlFor="password" className="block text-sm font-medium text-zinc-800 dark:text-zinc-200">
            পাসওয়ার্ড <span className="text-zinc-500">(Password)</span>
          </label>
          <input
            id="password"
            name="password"
            type="password"
            required
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            disabled={submitting}
            className="mt-1.5 block w-full rounded-xl border border-zinc-300 bg-white px-3.5 py-2.5 text-sm text-zinc-950 shadow-xs outline-none transition focus:border-zinc-900 focus:ring-2 focus:ring-zinc-900/10 disabled:opacity-60 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-50 dark:focus:border-zinc-300 dark:focus:ring-zinc-300/15"
          />
        </div>

        <button
          type="submit"
          disabled={submitting}
          className="flex w-full items-center justify-center rounded-xl bg-zinc-900 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-zinc-800 disabled:cursor-not-allowed disabled:opacity-60 dark:bg-zinc-100 dark:text-zinc-950 dark:hover:bg-zinc-200"
        >
          {submitting ? "লগইন হচ্ছে..." : "লগইন (Log in)"}
        </button>
      </form>
    </div>
  );
}
