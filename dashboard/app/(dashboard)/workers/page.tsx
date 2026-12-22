import Link from "next/link";
import { Suspense } from "react";
import { Pagination } from "@/components/pagination";
import { Badge, runStatusTone } from "@/components/status-badge";
import {
  PAGE_SIZE,
  RUN_STATUSES,
  WORKER_NAMES,
  type RunStatus,
  type WorkerName,
  type WorkerRunRow,
} from "@/lib/db-types";
import {
  firstParam,
  formatDateTimeBn,
  formatDuration,
  parsePageParam,
  RUN_STATUS_LABELS,
  WORKER_LABELS,
} from "@/lib/format";
import { requireAdmin } from "@/lib/supabase/require-admin";

type WorkersPageProps = {
  searchParams: Promise<{
    worker?: string | string[];
    status?: string | string[];
    page?: string | string[];
  }>;
};

function filterHref(worker?: string, status?: string): string {
  const sp = new URLSearchParams();
  if (worker) sp.set("worker", worker);
  if (status) sp.set("status", status);
  const qs = sp.toString();
  return qs ? `/workers?${qs}` : "/workers";
}

async function WorkersContent({ searchParams }: WorkersPageProps) {
  const { supabase } = await requireAdmin();
  const sp = await searchParams;

  const rawWorker = firstParam(sp.worker);
  const rawStatus = firstParam(sp.status);
  const selectedWorker = WORKER_NAMES.includes(rawWorker as WorkerName)
    ? (rawWorker as WorkerName)
    : undefined;
  const selectedStatus = RUN_STATUSES.includes(rawStatus as RunStatus)
    ? (rawStatus as RunStatus)
    : undefined;
  const page = parsePageParam(sp.page);
  const from = (page - 1) * PAGE_SIZE;
  const to = from + PAGE_SIZE - 1;

  let query = supabase
    .from("worker_runs")
    .select("id,worker,started_at,finished_at,status,stats,errors", {
      count: "exact",
    })
    .order("started_at", { ascending: false })
    .range(from, to);

  if (selectedWorker) {
    query = query.eq("worker", selectedWorker);
  }
  if (selectedStatus) {
    query = query.eq("status", selectedStatus);
  }

  const { data, count, error } = await query;
  const runs = (data ?? []) as WorkerRunRow[];
  const totalCount = count ?? 0;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-zinc-950 dark:text-zinc-50">
          ওয়ার্কার রান <span className="text-base font-normal text-zinc-500">(Workers)</span>
        </h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          প্রতিটি ওয়ার্কারের রান হিস্ট্রি, সময়কাল, পরিসংখ্যান ও এরর।
        </p>
      </div>

      {/* Filters */}
      <div className="space-y-3 rounded-2xl border border-zinc-200 bg-white p-4 shadow-xs dark:border-zinc-800 dark:bg-zinc-900">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 text-xs font-medium text-zinc-500">ওয়ার্কার:</span>
          <Link
            href={filterHref(undefined, selectedStatus)}
            className={`rounded-lg px-2.5 py-1 text-xs font-medium transition ${
              !selectedWorker
                ? "bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-950"
                : "bg-zinc-100 text-zinc-700 hover:bg-zinc-200 dark:bg-zinc-800 dark:text-zinc-300"
            }`}
          >
            সব
          </Link>
          {WORKER_NAMES.map((worker) => (
            <Link
              key={worker}
              href={filterHref(worker, selectedStatus)}
              className={`rounded-lg px-2.5 py-1 text-xs font-medium transition ${
                selectedWorker === worker
                  ? "bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-950"
                  : "bg-zinc-100 text-zinc-700 hover:bg-zinc-200 dark:bg-zinc-800 dark:text-zinc-300"
              }`}
            >
              {worker}
            </Link>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 text-xs font-medium text-zinc-500">স্ট্যাটাস:</span>
          <Link
            href={filterHref(selectedWorker, undefined)}
            className={`rounded-lg px-2.5 py-1 text-xs font-medium transition ${
              !selectedStatus
                ? "bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-950"
                : "bg-zinc-100 text-zinc-700 hover:bg-zinc-200 dark:bg-zinc-800 dark:text-zinc-300"
            }`}
          >
            সব
          </Link>
          {RUN_STATUSES.map((status) => (
            <Link
              key={status}
              href={filterHref(selectedWorker, status)}
              className={`rounded-lg px-2.5 py-1 text-xs font-medium transition ${
                selectedStatus === status
                  ? "bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-950"
                  : "bg-zinc-100 text-zinc-700 hover:bg-zinc-200 dark:bg-zinc-800 dark:text-zinc-300"
              }`}
            >
              {status}
            </Link>
          ))}
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-900 dark:border-red-900 dark:bg-red-950/60 dark:text-red-200"
        >
          ডেটা লোড করতে ত্রুটি হয়েছে: {error.message}
        </div>
      )}

      {runs.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-zinc-300 bg-white p-10 text-center text-sm text-zinc-500 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-400">
          এই ফিল্টারে কোনো ওয়ার্কার রান পাওয়া যায়নি।
        </div>
      ) : (
        <div className="overflow-x-auto rounded-2xl border border-zinc-200 bg-white shadow-xs dark:border-zinc-800 dark:bg-zinc-900">
          <table className="min-w-full divide-y divide-zinc-200 text-left text-sm dark:divide-zinc-800">
            <thead className="bg-zinc-50 text-xs font-medium text-zinc-500 uppercase dark:bg-zinc-950/60 dark:text-zinc-400">
              <tr>
                <th className="px-4 py-3">ওয়ার্কার</th>
                <th className="px-4 py-3">শুরু (Started)</th>
                <th className="px-4 py-3">সময়কাল</th>
                <th className="px-4 py-3">স্ট্যাটাস</th>
                <th className="px-4 py-3">পরিসংখ্যান (Stats)</th>
                <th className="px-4 py-3">এরর (Errors)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-200 align-top dark:divide-zinc-800">
              {runs.map((run) => (
                <tr key={run.id} className="hover:bg-zinc-50/70 dark:hover:bg-zinc-800/30">
                  <td className="whitespace-nowrap px-4 py-3 font-medium text-zinc-950 dark:text-zinc-50">
                    <div>
                      {WORKER_LABELS[run.worker as WorkerName] ?? run.worker}
                    </div>
                    <div className="font-mono text-[11px] font-normal text-zinc-400">
                      #{run.id}
                    </div>
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 text-xs text-zinc-700 dark:text-zinc-300">
                    {formatDateTimeBn(run.started_at)}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 font-mono text-xs text-zinc-700 dark:text-zinc-300">
                    {formatDuration(run.started_at, run.finished_at)}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3">
                    <Badge tone={runStatusTone(run.status)}>
                      {RUN_STATUS_LABELS[run.status] ?? run.status}
                    </Badge>
                  </td>
                  <td className="px-4 py-3">
                    <pre className="max-w-xs overflow-x-auto rounded-lg bg-zinc-50 p-2 font-mono text-[11px] leading-relaxed text-zinc-800 dark:bg-zinc-950 dark:text-zinc-300">
                      {JSON.stringify(run.stats ?? {}, null, 2)}
                    </pre>
                  </td>
                  <td className="px-4 py-3">
                    {Array.isArray(run.errors) && run.errors.length > 0 ? (
                      <ul className="max-w-xs space-y-1 text-xs text-red-700 dark:text-red-300">
                        {run.errors.map((err, i) => (
                          <li
                            key={i}
                            className="break-words rounded bg-red-50 px-2 py-1 font-mono text-[11px] dark:bg-red-950/60"
                          >
                            {err}
                          </li>
                        ))}
                      </ul>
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
        basePath="/workers"
        page={page}
        totalCount={totalCount}
        params={{ worker: selectedWorker, status: selectedStatus }}
      />
    </div>
  );
}

export default function WorkersPage({ searchParams }: WorkersPageProps) {
  return (
    <Suspense
      fallback={
        <div className="space-y-4">
          <div className="h-8 w-48 animate-pulse rounded bg-zinc-200 dark:bg-zinc-800" />
          <div className="h-24 animate-pulse rounded-2xl bg-zinc-200/70 dark:bg-zinc-800/70" />
          <div className="h-80 animate-pulse rounded-2xl bg-zinc-200/70 dark:bg-zinc-800/70" />
        </div>
      }
    >
      <WorkersContent searchParams={searchParams} />
    </Suspense>
  );
}
