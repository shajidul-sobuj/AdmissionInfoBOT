import { Suspense } from "react";
import { PageSkeleton } from "@/components/page-skeleton";
import { StatusPill } from "@/components/status-pill";
import {
  SERVICE_GROUPS,
  SERVICE_LABELS,
  cronStatus,
  healthFreshness,
  usagePercent,
  worstStatus,
  type HealthStatus,
} from "@/lib/agents";
import type { ServiceHealthRow } from "@/lib/db-types";
import { formatTimeAgoBn } from "@/lib/format";
import { requireAdmin } from "@/lib/supabase/require-admin";

type Row = { service: string; status: HealthStatus; detail: string; latency: number | null; checkedAt: string | null };

const BANNER: Record<HealthStatus, { text: string; cls: string }> = {
  ok: { text: "সব ঠিক আছে", cls: "border-emerald-200 bg-emerald-50 text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-200" },
  unknown: { text: "কিছু তথ্য এখনো আসেনি", cls: "border-zinc-200 bg-zinc-50 text-zinc-800 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200" },
  degraded: { text: "কিছু সমস্যা আছে", cls: "border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-900 dark:bg-amber-950/50 dark:text-amber-200" },
  down: { text: "জরুরি সমস্যা আছে", cls: "border-red-200 bg-red-50 text-red-900 dark:border-red-900 dark:bg-red-950/50 dark:text-red-200" },
};

async function HealthContent() {
  const { supabase } = await requireAdmin();
  const [healthRes, lastRunRes] = await Promise.all([
    supabase.from("service_health").select("service,status,detail,latency_ms,checked_at"),
    supabase.from("worker_runs").select("started_at").order("started_at", { ascending: false }).limit(1),
  ]);
  const now = new Date();
  const byService = new Map(((healthRes.data ?? []) as ServiceHealthRow[]).map((r) => [r.service, r]));
  const lastStarted = (lastRunRes.data?.[0]?.started_at as string | undefined) ?? null;

  const rowFor = (service: string): Row => {
    if (service === "cron") {
      return {
        service,
        status: cronStatus(lastStarted, now),
        detail: lastStarted ? "শেষ রান থেকে হিসাব" : "এখনো কোনো রান হয়নি",
        latency: null,
        checkedAt: lastStarted,
      };
    }
    const r = byService.get(service);
    if (!r) return { service, status: "unknown", detail: "এখনো চেক হয়নি", latency: null, checkedAt: null };
    const status = healthFreshness(r.status, r.checked_at, now);
    return {
      service,
      status,
      detail: status === "unknown" && r.status !== "unknown" ? "পুরনো তথ্য" : (r.detail ?? ""),
      latency: r.latency_ms,
      checkedAt: r.checked_at,
    };
  };

  const groups = SERVICE_GROUPS.map((g) => ({ ...g, rows: g.services.map(rowFor) }));
  const overall = worstStatus(groups.flatMap((g) => g.rows.map((r) => r.status)));
  const banner = BANNER[overall];

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-zinc-950 dark:text-zinc-50">
          লাইভ স্ট্যাটাস <span className="text-base font-normal text-zinc-500">(Live status)</span>
        </h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          প্রতি রানের শুরুতে স্বাস্থ্য পরীক্ষক এগুলো চেক করে। AI-এর কোটা খরচ হয় না।
        </p>
      </div>

      <p role="status" className={`rounded-2xl border p-4 text-base font-semibold ${banner.cls}`}>
        {banner.text}
      </p>

      {healthRes.error && (
        <p role="alert" className="rounded-xl bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950/50 dark:text-red-300">
          ডেটা আনতে সমস্যা: {healthRes.error.message}
        </p>
      )}

      {groups.map((g) => (
        <section key={g.titleBn} aria-labelledby={`g-${g.titleBn}`} className="space-y-2">
          <h2 id={`g-${g.titleBn}`} className="text-sm font-semibold text-zinc-500 dark:text-zinc-400">
            {g.titleBn}
          </h2>
          <ul className="divide-y divide-zinc-200 overflow-hidden rounded-2xl border border-zinc-200 bg-white dark:divide-zinc-800 dark:border-zinc-800 dark:bg-zinc-900">
            {g.rows.map((r) => (
              <li key={r.service} className="flex flex-col gap-2 p-4 sm:flex-row sm:items-center sm:justify-between">
                <div className="min-w-0 sm:flex-1">
                  <p className="font-medium text-zinc-950 dark:text-zinc-50">{SERVICE_LABELS[r.service] ?? r.service}</p>
                  {r.detail && <p className="text-sm break-words text-zinc-600 dark:text-zinc-400">{r.detail}</p>}
                  <UsageBar detail={r.detail} status={r.status} />
                </div>
                <div className="flex shrink-0 flex-wrap items-center gap-3 text-xs text-zinc-500 dark:text-zinc-400">
                  {r.latency !== null && <span className="font-mono">{r.latency}ms</span>}
                  {r.checkedAt && <span>চেক: {formatTimeAgoBn(r.checkedAt, now)}</span>}
                  <StatusPill status={r.status} />
                </div>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

const BAR_COLOR: Record<HealthStatus, string> = {
  ok: "bg-emerald-500",
  degraded: "bg-amber-500",
  down: "bg-red-500",
  unknown: "bg-zinc-400",
};

/** Free-plan usage as a bar; the text above already states the numbers. */
function UsageBar({ detail, status }: { detail: string; status: HealthStatus }) {
  const pct = usagePercent(detail);
  if (pct === null) return null;
  return (
    <div
      role="progressbar"
      aria-label="ফ্রি সীমার কতটা ব্যবহার হয়েছে"
      aria-valuenow={pct}
      aria-valuemin={0}
      aria-valuemax={100}
      className="mt-2 h-2 w-full max-w-xs overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800"
    >
      <div className={`h-full rounded-full ${BAR_COLOR[status]}`} style={{ width: `${Math.max(pct, 2)}%` }} />
    </div>
  );
}

export default function HealthPage() {
  return (
    <Suspense fallback={<PageSkeleton />}>
      <HealthContent />
    </Suspense>
  );
}
