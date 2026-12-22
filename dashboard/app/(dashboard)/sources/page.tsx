import { Suspense } from "react";
import { Pagination } from "@/components/pagination";
import { Badge } from "@/components/status-badge";
import { PAGE_SIZE, type SourceRow } from "@/lib/db-types";
import {
  formatDateTimeBn,
  parsePageParam,
  safeExternalUrl,
} from "@/lib/format";
import { requireAdmin } from "@/lib/supabase/require-admin";
import { SourceControls } from "./source-controls";

type SourcesPageProps = {
  searchParams: Promise<{
    page?: string | string[];
  }>;
};

async function SourcesContent({ searchParams }: SourcesPageProps) {
  const { supabase } = await requireAdmin();
  const sp = await searchParams;
  const page = parsePageParam(sp.page);
  const from = (page - 1) * PAGE_SIZE;
  const to = from + PAGE_SIZE - 1;

  const { data, count, error } = await supabase
    .from("sources")
    .select(
      "id,name,url,kind,tier,enabled,baseline_done,last_checked_at,last_success_at,fail_count,last_error,created_at,updated_at",
      { count: "exact" },
    )
    .order("created_at", { ascending: false })
    .range(from, to);

  const sources = (data ?? []) as SourceRow[];
  const totalCount = count ?? 0;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-zinc-950 dark:text-zinc-50">
          সোর্স ও হেলথ <span className="text-base font-normal text-zinc-500">(Sources)</span>
        </h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          সোর্স চালু/বন্ধ করুন এবং টিয়ার (1–3) পরিবর্তন করুন।
        </p>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-900 dark:border-red-900 dark:bg-red-950/60 dark:text-red-200"
        >
          সোর্স লোড করতে ত্রুটি হয়েছে: {error.message}
        </div>
      )}

      {sources.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-zinc-300 bg-white p-10 text-center text-sm text-zinc-500 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-400">
          কোনো সোর্স পাওয়া যায়নি।
        </div>
      ) : (
        <div className="overflow-x-auto rounded-2xl border border-zinc-200 bg-white shadow-xs dark:border-zinc-800 dark:bg-zinc-900">
          <table className="min-w-full divide-y divide-zinc-200 text-left text-sm dark:divide-zinc-800">
            <thead className="bg-zinc-50 text-xs font-medium text-zinc-500 uppercase dark:bg-zinc-950/60 dark:text-zinc-400">
              <tr>
                <th className="px-4 py-3">নাম ও URL</th>
                <th className="px-4 py-3">নিয়ন্ত্রণ (Enabled / Tier)</th>
                <th className="px-4 py-3">শেষ সফল রান</th>
                <th className="px-4 py-3">ব্যর্থতা (Fail count)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-200 align-top dark:divide-zinc-800">
              {sources.map((src) => {
                const safeUrl = safeExternalUrl(src.url);
                return (
                  <tr key={src.id} className="hover:bg-zinc-50/70 dark:hover:bg-zinc-800/30">
                    <td className="max-w-md px-4 py-3">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium text-zinc-950 dark:text-zinc-50">
                          {src.name}
                        </span>
                        <Badge tone="neutral">{src.kind}</Badge>
                      </div>
                      <div className="mt-1 truncate text-xs">
                        {safeUrl ? (
                          <a
                            href={safeUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="font-mono text-sky-700 underline underline-offset-2 hover:text-sky-900 dark:text-sky-400"
                          >
                            {src.url}
                          </a>
                        ) : (
                          <span className="font-mono text-zinc-500">{src.url}</span>
                        )}
                      </div>
                      {src.last_error && (
                        <p className="mt-1.5 break-words rounded bg-red-50 px-2 py-1 font-mono text-[11px] text-red-800 dark:bg-red-950/60 dark:text-red-200">
                          {src.last_error}
                        </p>
                      )}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <SourceControls
                        sourceId={src.id}
                        initialEnabled={src.enabled}
                        initialTier={src.tier}
                      />
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-xs text-zinc-700 dark:text-zinc-300">
                      {formatDateTimeBn(src.last_success_at)}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <Badge
                        tone={
                          src.fail_count >= 3
                            ? "danger"
                            : src.fail_count > 0
                              ? "warning"
                              : "success"
                        }
                      >
                        {src.fail_count}
                      </Badge>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <Pagination basePath="/sources" page={page} totalCount={totalCount} />
    </div>
  );
}

export default function SourcesPage({ searchParams }: SourcesPageProps) {
  return (
    <Suspense
      fallback={
        <div className="space-y-4">
          <div className="h-8 w-48 animate-pulse rounded bg-zinc-200 dark:bg-zinc-800" />
          <div className="h-72 animate-pulse rounded-2xl bg-zinc-200/70 dark:bg-zinc-800/70" />
        </div>
      }
    >
      <SourcesContent searchParams={searchParams} />
    </Suspense>
  );
}
