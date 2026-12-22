import Link from "next/link";
import { Suspense } from "react";
import { Pagination } from "@/components/pagination";
import { Badge } from "@/components/status-badge";
import {
  CHANGE_STATUSES,
  PAGE_SIZE,
  type ChangeRow,
  type ChangeStatus,
} from "@/lib/db-types";
import {
  CHANGE_STATUS_LABELS,
  firstParam,
  formatDateTimeBn,
  parsePageParam,
} from "@/lib/format";
import { requireAdmin } from "@/lib/supabase/require-admin";
import { ChangeActions } from "./change-actions";

type ChangesPageProps = {
  searchParams: Promise<{
    status?: string | string[];
    page?: string | string[];
  }>;
};

type ChangeWithRelations = ChangeRow & {
  admission_cycles?: {
    session: string;
    institutions?: { name_bn: string; short: string | null } | null;
  } | null;
};

function changeBadgeTone(status: ChangeStatus) {
  switch (status) {
    case "pending":
      return "warning" as const;
    case "applied":
      return "success" as const;
    default:
      return "neutral" as const;
  }
}

async function ChangesContent({ searchParams }: ChangesPageProps) {
  const { supabase, email } = await requireAdmin();
  const sp = await searchParams;

  const rawStatus = firstParam(sp.status);
  const selectedStatus: ChangeStatus | "all" =
    rawStatus === "all"
      ? "all"
      : CHANGE_STATUSES.includes(rawStatus as ChangeStatus)
        ? (rawStatus as ChangeStatus)
        : "pending";

  const page = parsePageParam(sp.page);
  const from = (page - 1) * PAGE_SIZE;
  const to = from + PAGE_SIZE - 1;

  let query = supabase
    .from("changes")
    .select(
      "id,entity,entity_id,cycle_id,field,old_value,new_value,document_id,status,decided_by,created_at,admission_cycles(session,institutions(name_bn,short))",
      { count: "exact" },
    )
    .order("created_at", { ascending: false })
    .range(from, to);

  if (selectedStatus !== "all") {
    query = query.eq("status", selectedStatus);
  }

  const { data, count, error } = await query;
  const changes = (data ?? []) as unknown as ChangeWithRelations[];
  const totalCount = count ?? 0;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-zinc-950 dark:text-zinc-50">
          প্রস্তাবিত পরিবর্তন <span className="text-base font-normal text-zinc-500">(Changes)</span>
        </h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          তারিখ বা প্রোফাইলের প্রস্তাবিত পরিবর্তনগুলো যাচাই করে অনুমোদন বা বাতিল করুন।
        </p>
      </div>

      {/* Status filter */}
      <div className="flex flex-wrap gap-1.5">
        {(["pending", "applied", "rejected", "all"] as const).map((status) => {
          const active = selectedStatus === status;
          return (
            <Link
              key={status}
              href={`/changes?status=${status}`}
              className={`rounded-xl border px-3 py-1.5 text-xs font-medium transition ${
                active
                  ? "border-zinc-900 bg-zinc-900 text-white dark:border-zinc-100 dark:bg-zinc-100 dark:text-zinc-950"
                  : "border-zinc-200 bg-white text-zinc-700 hover:bg-zinc-100 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300"
              }`}
            >
              {status === "all" ? "সব (All)" : CHANGE_STATUS_LABELS[status]}
            </Link>
          );
        })}
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-900 dark:border-red-900 dark:bg-red-950/60 dark:text-red-200"
        >
          ডেটা লোড করতে ত্রুটি হয়েছে: {error.message}
        </div>
      )}

      {changes.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-zinc-300 bg-white p-10 text-center text-sm text-zinc-500 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-400">
          এই বিভাগে কোনো পরিবর্তন নেই।
        </div>
      ) : (
        <div className="space-y-3">
          {changes.map((ch) => {
            const cycle = ch.admission_cycles;
            const inst = cycle?.institutions;
            return (
              <article
                key={ch.id}
                className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-xs sm:p-5 dark:border-zinc-800 dark:bg-zinc-900"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-semibold text-zinc-500">
                      #{ch.id}
                    </span>
                    <Badge tone={changeBadgeTone(ch.status)}>
                      {CHANGE_STATUS_LABELS[ch.status] ?? ch.status}
                    </Badge>
                    <span className="rounded-md bg-zinc-100 px-2 py-0.5 font-mono text-xs text-zinc-800 dark:bg-zinc-800 dark:text-zinc-200">
                      {ch.entity}
                      {ch.entity_id ? `#${ch.entity_id}` : ""} · {ch.field}
                    </span>
                    {inst && (
                      <span className="text-xs font-medium text-zinc-700 dark:text-zinc-300">
                        {inst.short ? `${inst.short} — ` : ""}
                        {inst.name_bn} ({cycle?.session})
                      </span>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center gap-3 text-xs text-zinc-500">
                    {ch.document_id && (
                      <Link
                        href={`/documents/${ch.document_id}`}
                        className="font-medium text-zinc-700 underline underline-offset-2 hover:text-zinc-950 dark:text-zinc-300 dark:hover:text-white"
                      >
                        উৎস ডকুমেন্ট #{ch.document_id}
                      </Link>
                    )}
                    <span>{formatDateTimeBn(ch.created_at)}</span>
                  </div>
                </div>

                {/* Old -> New */}
                <div className="mt-3 grid gap-2 sm:grid-cols-2">
                  <div className="rounded-xl border border-zinc-200 bg-zinc-50 p-3 dark:border-zinc-800 dark:bg-zinc-950">
                    <p className="text-[11px] font-medium text-zinc-500 uppercase">
                      আগের মান (Old)
                    </p>
                    <p className="mt-1 whitespace-pre-wrap break-words text-sm text-zinc-700 dark:text-zinc-300">
                      {ch.old_value || "— (খালি)"}
                    </p>
                  </div>
                  <div className="rounded-xl border border-emerald-200 bg-emerald-50/50 p-3 dark:border-emerald-900/60 dark:bg-emerald-950/30">
                    <p className="text-[11px] font-medium text-emerald-700 uppercase dark:text-emerald-400">
                      নতুন মান (New)
                    </p>
                    <p className="mt-1 whitespace-pre-wrap break-words text-sm font-medium text-zinc-950 dark:text-zinc-50">
                      {ch.new_value || "— (খালি)"}
                    </p>
                  </div>
                </div>

                <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
                  {ch.status === "pending" ? (
                    <ChangeActions changeId={ch.id} adminEmail={email} />
                  ) : (
                    <span className="text-xs text-zinc-500">
                      সিদ্ধান্তকারী:{" "}
                      <span className="font-mono">{ch.decided_by ?? "—"}</span>
                    </span>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      )}

      <Pagination
        basePath="/changes"
        page={page}
        totalCount={totalCount}
        params={{ status: selectedStatus }}
      />
    </div>
  );
}

export default function ChangesPage({ searchParams }: ChangesPageProps) {
  return (
    <Suspense
      fallback={
        <div className="space-y-4">
          <div className="h-8 w-52 animate-pulse rounded bg-zinc-200 dark:bg-zinc-800" />
          <div className="h-44 animate-pulse rounded-2xl bg-zinc-200/70 dark:bg-zinc-800/70" />
        </div>
      }
    >
      <ChangesContent searchParams={searchParams} />
    </Suspense>
  );
}
