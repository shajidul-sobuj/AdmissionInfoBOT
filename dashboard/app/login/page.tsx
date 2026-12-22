import { Suspense } from "react";
import { LoginForm } from "./login-form";

type LoginPageProps = {
  searchParams: Promise<{
    error?: string | string[];
    next?: string | string[];
  }>;
};

async function LoginFormWithParams({ searchParams }: LoginPageProps) {
  const params = await searchParams;
  const error = Array.isArray(params.error) ? params.error[0] : params.error;
  const next = Array.isArray(params.next) ? params.next[0] : params.next;

  return <LoginForm initialError={error} nextPath={next} />;
}

export default function LoginPage({ searchParams }: LoginPageProps) {
  return (
    <div className="flex min-h-full flex-1 items-center justify-center bg-zinc-50 px-4 py-12 dark:bg-zinc-950">
      <main className="w-full max-w-md rounded-2xl border border-zinc-200 bg-white p-6 shadow-xs sm:p-8 dark:border-zinc-800 dark:bg-zinc-900">
        <div className="mb-6">
          <p className="text-xs font-medium tracking-wide text-zinc-500 uppercase dark:text-zinc-400">
            Admission Bot Admin
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-zinc-950 dark:text-zinc-50">
            ভর্তি সংবাদ বট ড্যাশবোর্ড
          </h1>
          <p className="mt-1.5 text-sm text-zinc-600 dark:text-zinc-400">
            লগইন করতে আপনার অনুমোদিত অ্যাডমিন ইমেইল দিন। ইমেইলে একটি ম্যাজিক লিংক
            পাঠানো হবে।
          </p>
        </div>

        <Suspense
          fallback={
            <div className="h-32 animate-pulse rounded-xl bg-zinc-100 dark:bg-zinc-800" />
          }
        >
          <LoginFormWithParams searchParams={searchParams} />
        </Suspense>
      </main>
    </div>
  );
}
