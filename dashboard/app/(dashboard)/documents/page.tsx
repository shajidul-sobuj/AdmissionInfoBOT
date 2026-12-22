import Link from "next/link";
import { Suspense } from "react";
import { Pagination } from "@/components/pagination";
import { Badge, docStatusTone } from "@/components/status-badge";
import {
  DOC_STATUSES,
  PAGE_SIZE,
  type DocStatus,
  type DocumentRow,
} from "@/lib/db-types";
import {
  DOC_STATUS_LABELS,
  firstParam,
  formatDateTimeBn,
  parsePageParam,
} from "@/lib/format";
import { requireAdmin } from "@/lib/supabase/require-admin";

type DocumentsPageProps = {
  searchParams: Promise<{
    status?: string | string[];
    page?: string | string[];
  }>;
};

type DocumentWithSource = Pick<
  DocumentRow,
  | "id"
  | "title"
  | "tier"
  | "status"
  | "published_at"
  | "created_at"
  | "error"
  | "public"
  | "baseline"
> & {
  sources?: { name: string } | null;
};

async function DocumentsContent({ searchParams }: DocumentsPageProps) {
  const { supabase } = await requireAdmin();
  const sp = await searchParams;

  const rawStatus = firstParam(sp.status);
  const selectedStatus = DOC_STATUSES.includes(rawStatus as DocStatus)
    ? (rawStatus as DocStatus)
    : undefined;

  const page = parsePageParam(sp.page);
  const from = (page - 1) * PAGE_SIZE;
  const to = from + PAGE_SIZE - 1;

  let query = supabase
    .from("documents")
    .select(
      "id,title,tier,status,published_at,created_at,error,public,baseline,sources(name)",
      { count: "exact" },
    )
    .order("created_at", { ascending: false })
    .range(from, to);

  if (selectedStatus) {
    query = query.eq("status", selectedStatus);
  }

  const { data, count, error } = await query;
  const docs = (data ?? []) as unknown as DocumentWithSource[];
  const totalCount = count ?? 0;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-zinc-950 dark:text-zinc-50">
          ডকুমেন্ট ও এক্সট্রাকশন <span className="text-base font-normal text-zinc-500">(Documents)</span>
        </h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          সংগৃহীত নোটিশের তালিকা। বিস্তারিত, মূল টেক্সট এবং AI আউটপুট দেখতে শিরোনামে ক্লিক করুন।
        </p>
      </div>

      {/* Status filter */}
      <div className="flex flex-wrap gap-1.5">
        <Link
          href="/documents"
          className={`rounded-xl border px-3 py-1.5 text-xs font-medium transition ${
            !selectedStatus
              ? "border-zinc-900 bg-zinc-900 text-white dark:border-zinc-100 dark:bg-zinc-100 dark:text-zinc-950"
              : "border-zinc-200 bg-white text-zinc-700 hover:bg-zinc-100 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300"
          }`}
        >
          সব (All)
        </Link>
        {DOC_STATUSES.map((status) => {
          const active = selectedStatus === status;
          return (
            <Link
              key={status}
              href={`/documents?status=${status}`}
              className={`rounded-xl border px-3 py-1.5 text-xs font-medium transition ${
                active
                  ? "border-zinc-900 bg-zinc-900 text-white dark:border-zinc-100 dark:bg-zinc-100 dark:text-zinc-950"
                  : "border-zinc-200 bg-white text-zinc-700 hover:bg-zinc-100 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300"
              }`}
            >
              {DOC_STATUS_LABELS[status]}
            </Link>
          );
        })}
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-900 dark:border-red-900 dark:bg-red-950/60 dark:text-red-200"
        >
          ডকুমেন্ট লোড করতে ত্রুটি হয়েছে: {error.message}
        </div>
      )}

      {docs.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-zinc-300 bg-white p-10 text-center text-sm text-zinc-500 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-400">
          কোনো ডকুমেন্ট পাওয়া যায়নি।
        </div>
      ) : (
        <div className="overflow-x-auto rounded-2xl border border-zinc-200 bg-white shadow-xs dark:border-zinc-800 dark:bg-zinc-900">
          <table className="min-w-full divide-y divide-zinc-200 text-left text-sm dark:divide-zinc-800">
            <thead className="bg-zinc-50 text-xs font-medium text-zinc-500 uppercase dark:bg-zinc-950/60 dark:text-zinc-400">
              <tr>
                <th className="px-4 py-3">শিরোনাম (Title)</th>
                <th className="px-4 py-3">সোর্স</th>
                <th className="px-4 py-3">টিয়ার</th>
                <th className="px-4 py-3">স্ট্যাটাস</th>
                <th className="px-4 py-3">প্রকাশের তারিখ</th>
                <th className="px-4 py-3">এরর</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-200 align-top dark:divide-zinc-800">
              {docs.map((doc) => (
                <tr key={doc.id} className="hover:bg-zinc-50/70 dark:hover:bg-zinc-800/30">
                  <td className="max-w-md px-4 py-3">
                    <Link
                      href={`/documents/${doc.id}`}
                      className="font-medium text-zinc-950 hover:underline dark:text-zinc-50"
                    >
                      {doc.title || `(শিরোনামহীন #${doc.id})`}
                    </Link>
                    <div className="mt-1 flex flex-wrap items-center gap-1.5 font-mono text-[11px] text-zinc-400">
                      <span>#{doc.id}</span>
                      {doc.public && (
                        <span className="rounded bg-emerald-100 px-1.5 py-0.5 text-[10px] text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300">
                          public
                        </span>
                      )}
                      {doc.baseline && (
                        <span className="rounded bg-zinc-100 px-1.5 py-0.5 text-[10px] text-zinc-600 dark:bg-zinc-800 dark:text-zinc-400">
                          baseline
                        </span>
                      )}
                    </div>
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 text-xs text-zinc-700 dark:text-zinc-300">
                    {doc.sources?.name ?? "—"}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 font-mono text-xs text-zinc-700 dark:text-zinc-300">
                    T{doc.tier}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3">
                    <Badge tone={docStatusTone(doc.status)}>
                      {DOC_STATUS_LABELS[doc.status] ?? doc.status}
                    </Badge>
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 text-xs text-zinc-600 dark:text-zinc-400">
                    {formatDateTimeBn(doc.published_at ?? doc.created_at)}
                  </td>
                  <td className="max-w-xs px-4 py-3">
                    {doc.error ? (
                      <p className="line-clamp-2 break-words font-mono text-xs text-red-700 dark:text-red-300">
                        {doc.error}
                      </p>
                    ) : (
                      <span className="text-xs text-zinc-400">—</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Pagination
        basePath="/documents"
        page={page}
        totalCount={totalCount}
        params={{ status: selectedStatus }}
      />
    </div>
  );
}

export default function DocumentsPage({ searchParams }: DocumentsPageProps) {
  return (
    <Suspense
      fallback={
        <div className="space-y-4">
          <div className="h-8 w-52 animate-pulse rounded bg-zinc-200 dark:bg-zinc-800" />
          <div className="h-80 animate-pulse rounded-2xl bg-zinc-200/70 dark:bg-zinc-800/70" />
        </div>
      }
    >
      <DocumentsContent searchParams={searchParams} />
    </Suspense>
  );
}
