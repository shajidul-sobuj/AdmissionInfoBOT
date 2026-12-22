import { Suspense } from "react";
import { Pagination } from "@/components/pagination";
import { PAGE_SIZE } from "@/lib/db-types";
import { firstParam, parsePageParam } from "@/lib/format";
import { requireAdmin } from "@/lib/supabase/require-admin";
import {
  InstitutionCard,
  type InstitutionWithCycles,
} from "./institution-card";

type InstitutionsPageProps = {
  searchParams: Promise<{
    q?: string | string[];
    page?: string | string[];
  }>;
};

async function InstitutionsContent({ searchParams }: InstitutionsPageProps) {
  const { supabase } = await requireAdmin();
  const sp = await searchParams;

  const q = firstParam(sp.q)?.trim() ?? "";
  const page = parsePageParam(sp.page);
  const from = (page - 1) * PAGE_SIZE;
  const to = from + PAGE_SIZE - 1;

  let query = supabase
    .from("institutions")
    .select(
      "*, admission_cycles(*, units(*), timeline_events(*))",
      { count: "exact" },
    )
    .order("created_at", { ascending: false })
    .range(from, to);

  if (q) {
    const safeQ = q.replace(/[,()]/g, " ");
    query = query.or(
      `name_bn.ilike.%${safeQ}%,name_en.ilike.%${safeQ}%,slug.ilike.%${safeQ}%,short.ilike.%${safeQ}%`,
    );
  }

  const { data, count, error } = await query;
  const rawInstitutions = (data ?? []) as unknown as InstitutionWithCycles[];
  const institutions = rawInstitutions.map((inst) => ({
    ...inst,
    admission_cycles: [...(inst.admission_cycles ?? [])]
      .sort((a, b) => b.session.localeCompare(a.session))
      .map((c) => ({
        ...c,
        units: [...(c.units ?? [])].sort((a, b) => a.code.localeCompare(b.code)),
        timeline_events: [...(c.timeline_events ?? [])].sort((a, b) =>
          (b.date ?? "").localeCompare(a.date ?? ""),
        ),
      })),
  }));
  const totalCount = count ?? 0;

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-zinc-950 dark:text-zinc-50">
            প্রতিষ্ঠান ও ভর্তি সেশন{" "}
            <span className="text-base font-normal text-zinc-500">
              (Institutions &amp; Cycles)
            </span>
          </h1>
          <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
            নতুন সেশন যোগ করুন, প্রোফাইল তথ্য সম্পাদনা করুন, এবং ইউনিট ও টাইমলাইন দেখুন।
          </p>
        </div>

        <form action="/institutions" method="get" className="flex gap-2">
          <input
            type="search"
            name="q"
            defaultValue={q}
            placeholder="নাম বা slug খুঁজুন..."
            className="w-48 rounded-xl border border-zinc-300 bg-white px-3 py-1.5 text-sm outline-none focus:border-zinc-900 sm:w-56 dark:border-zinc-700 dark:bg-zinc-900"
          />
          <button
            type="submit"
            className="rounded-xl bg-zinc-900 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-zinc-800 dark:bg-zinc-100 dark:text-zinc-950"
          >
            খুঁজুন
          </button>
        </form>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-900 dark:border-red-900 dark:bg-red-950/60 dark:text-red-200"
        >
          ডেটা লোড করতে ত্রুটি হয়েছে: {error.message}
        </div>
      )}

      {institutions.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-zinc-300 bg-white p-10 text-center text-sm text-zinc-500 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-400">
          কোনো প্রতিষ্ঠান পাওয়া যায়নি।
        </div>
      ) : (
        <div className="space-y-4">
          {institutions.map((inst) => (
            <InstitutionCard key={inst.id} institution={inst} />
          ))}
        </div>
      )}

      <Pagination
        basePath="/institutions"
        page={page}
        totalCount={totalCount}
        params={{ q: q || undefined }}
      />
    </div>
  );
}

export default function InstitutionsPage({ searchParams }: InstitutionsPageProps) {
  return (
    <Suspense
      fallback={
        <div className="space-y-4">
          <div className="h-8 w-64 animate-pulse rounded bg-zinc-200 dark:bg-zinc-800" />
          <div className="h-44 animate-pulse rounded-2xl bg-zinc-200/70 dark:bg-zinc-800/70" />
        </div>
      }
    >
      <InstitutionsContent searchParams={searchParams} />
    </Suspense>
  );
}
