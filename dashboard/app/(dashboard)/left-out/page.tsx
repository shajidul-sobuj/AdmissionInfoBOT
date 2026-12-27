import { Suspense } from "react";
import { PageSkeleton } from "@/components/page-skeleton";
import { Pagination } from "@/components/pagination";
import { PAGE_SIZE } from "@/lib/db-types";
import { parsePageParam, type LeftOutRow } from "@/lib/format";
import { requireAdmin } from "@/lib/supabase/require-admin";
import { LeftOutList } from "./left-out-list";

type LeftOutPageProps = { searchParams: Promise<{ page?: string | string[] }> };

async function LeftOutContent({ searchParams }: LeftOutPageProps) {
  const { supabase } = await requireAdmin();
  const page = parsePageParam((await searchParams).page);
  const { data, error } = await supabase.rpc("admin_left_out_page", {
    p_offset: (page - 1) * PAGE_SIZE,
    p_limit: PAGE_SIZE,
  });
  const { total, rows } = (data ?? { total: 0, rows: [] }) as { total: number; rows: LeftOutRow[] };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-zinc-950 dark:text-zinc-50">
          বাদ দেওয়া নোটিশ <span className="text-base font-normal text-zinc-500">(Left out)</span>
        </h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          বট যেগুলোকে ভর্তির খবর মনে করেনি। দরকারি কিছু থাকলে পোস্ট বানাতে বলুন। বট পোস্ট বানিয়ে আগে আপনার
          অনুমোদন চাইবে।
        </p>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-900 dark:border-red-900 dark:bg-red-950/60 dark:text-red-200"
        >
          তালিকা আনা যায়নি: {error.message}
        </div>
      )}

      {!error && rows.length === 0 && (
        <div className="rounded-2xl border border-dashed border-zinc-300 bg-white p-10 text-center text-sm text-zinc-500 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-400">
          নতুন কোনো নোটিশ বাদ পড়েনি।
        </div>
      )}

      {rows.length > 0 && <LeftOutList rows={rows} />}

      <Pagination basePath="/left-out" page={page} totalCount={total} params={{}} />
    </div>
  );
}

export default function LeftOutPage({ searchParams }: LeftOutPageProps) {
  return (
    <Suspense fallback={<PageSkeleton />}>
      <LeftOutContent searchParams={searchParams} />
    </Suspense>
  );
}
