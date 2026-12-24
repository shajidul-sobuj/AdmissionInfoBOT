import Link from "next/link";
import { Suspense } from "react";
import { PageSkeleton } from "@/components/page-skeleton";
import { StatusPill } from "@/components/status-pill";
import { activityHref } from "@/lib/activity";
import { loadAgentOverview } from "@/lib/agent-data";
import {
  AGENTS,
  SERVICE_GROUPS,
  agentStatus,
  cronStatus,
  healthFreshness,
  worstStatus,
  type HealthStatus,
} from "@/lib/agents";
import type { ActivityRow, ServiceHealthRow } from "@/lib/db-types";
import { formatTimeAgoBn, getDhakaTodayStartIso } from "@/lib/format";
import { runNowConfigured } from "@/lib/run-now-config";
import { requireAdmin } from "@/lib/supabase/require-admin";
import { RunNowButton } from "./agents/run-now-button";

function Kpi({ label, value, href, alert }: { label: string; value: number; href: string; alert?: boolean }) {
  return (
    <Link
      href={href}
      className="rounded-2xl border border-zinc-200 bg-white p-4 transition hover:border-zinc-400 focus-visible:outline-2 focus-visible:outline-zinc-900 dark:border-zinc-800 dark:bg-zinc-900 dark:hover:border-zinc-600"
    >
      <p className="text-sm text-zinc-600 dark:text-zinc-400">{label}</p>
      <p
        className={`mt-1 font-mono text-3xl font-semibold ${
          alert && value > 0 ? "text-amber-700 dark:text-amber-400" : "text-zinc-950 dark:text-zinc-50"
        }`}
      >
        {value}
      </p>
    </Link>
  );
}

async function OverviewContent() {
  const { supabase } = await requireAdmin();
  const now = new Date();
  const todayStart = getDhakaTodayStartIso(now);
  const dayAgo = new Date(now.getTime() - 86_400_000).toISOString();

  const [pendingPosts, pendingChanges, sentToday, newToday, failedRuns, paused, health, activity, overview] =
    await Promise.all([
      supabase.from("posts").select("*", { count: "exact", head: true }).eq("status", "pending_approval"),
      supabase.from("changes").select("*", { count: "exact", head: true }).eq("status", "pending"),
      supabase
        .from("posts")
        .select("*", { count: "exact", head: true })
        .eq("status", "posted")
        .neq("kind", "alert")
        .gte("posted_at", todayStart),
      supabase
        .from("documents")
        .select("*", { count: "exact", head: true })
        .eq("baseline", false)
        .gte("created_at", todayStart),
      supabase
        .from("worker_runs")
        .select("*", { count: "exact", head: true })
        .eq("status", "failed")
        .gte("started_at", dayAgo),
      supabase.from("settings").select("value").eq("key", "paused").maybeSingle(),
      supabase.from("service_health").select("service,status,detail,latency_ms,checked_at"),
      supabase
        .from("activity_feed")
        .select("at,agent,level,title,ref_type,ref_id")
        .not("at", "is", null)
        .order("at", { ascending: false })
        .limit(10),
      loadAgentOverview(supabase),
    ]);

  const healthRows = new Map(((health.data ?? []) as ServiceHealthRow[]).map((r) => [r.service, r]));
  const lastStarted = AGENTS.flatMap((a) => overview.byAgent.get(a.key) ?? [])
    .map((r) => r.started_at)
    .sort()
    .at(-1) ?? null;
  const serviceStatus = (s: string): HealthStatus => {
    if (s === "cron") return cronStatus(lastStarted, now);
    const r = healthRows.get(s);
    return r ? healthFreshness(r.status, r.checked_at, now) : "unknown";
  };
  const activityRows = (activity.data ?? []) as ActivityRow[];
  const agentName = Object.fromEntries(AGENTS.map((a) => [a.key, a.nameBn] as const)) as Record<string, string>;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-zinc-950 dark:text-zinc-50">
            ওভারভিউ <span className="text-base font-normal text-zinc-500">(Overview)</span>
          </h1>
          <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
            শেষ রান: {formatTimeAgoBn(lastStarted, now)}
          </p>
        </div>
        {runNowConfigured() && <RunNowButton />}
      </div>

      {paused.data?.value === true && (
        <p role="status" className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm font-medium text-amber-900 dark:border-amber-900 dark:bg-amber-950/50 dark:text-amber-200">
          অটো-পোস্ট পজ করা আছে। <Link href="/settings" className="underline">সেটিংসে চালু করুন</Link>
        </p>
      )}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <Kpi label="অনুমোদনের অপেক্ষায়" value={pendingPosts.count ?? 0} href="/posts" alert />
        <Kpi label="পরিবর্তন রিভিউ" value={pendingChanges.count ?? 0} href="/changes" alert />
        <Kpi label="আজ চ্যানেলে পোস্ট" value={sentToday.count ?? 0} href="/posts" />
        <Kpi label="আজ নতুন নোটিশ" value={newToday.count ?? 0} href="/documents" />
        <Kpi label="ব্যর্থ রান (২৪ ঘণ্টা)" value={failedRuns.count ?? 0} href="/activity?level=error" alert />
      </div>

      <section aria-labelledby="health-title" className="space-y-2">
        <div className="flex items-center justify-between">
          <h2 id="health-title" className="text-lg font-semibold text-zinc-950 dark:text-zinc-50">লাইভ স্ট্যাটাস</h2>
          <Link href="/health" className="text-sm text-zinc-600 hover:underline dark:text-zinc-400">বিস্তারিত →</Link>
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          {SERVICE_GROUPS.map((g) => (
            <Link
              key={g.titleBn}
              href="/health"
              className="flex items-center justify-between gap-2 rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900"
            >
              <span className="font-medium text-zinc-900 dark:text-zinc-100">{g.titleBn}</span>
              <StatusPill status={worstStatus(g.services.map(serviceStatus))} />
            </Link>
          ))}
        </div>
      </section>

      <section aria-labelledby="agents-title" className="space-y-2">
        <div className="flex items-center justify-between">
          <h2 id="agents-title" className="text-lg font-semibold text-zinc-950 dark:text-zinc-50">এজেন্ট</h2>
          <Link href="/agents" className="text-sm text-zinc-600 hover:underline dark:text-zinc-400">সব এজেন্ট →</Link>
        </div>
        <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
          {AGENTS.map((a) => {
            const runs = overview.byAgent.get(a.key) ?? [];
            const st = agentStatus(runs, overview.enabled(a.key));
            const Icon = a.icon;
            return (
              <li key={a.key}>
                <Link
                  href={`/agents/${a.key}`}
                  className="flex min-h-14 items-center justify-between gap-2 rounded-xl border border-zinc-200 bg-white px-3 py-2 dark:border-zinc-800 dark:bg-zinc-900"
                >
                  <span className="flex min-w-0 items-center gap-2">
                    <Icon className="size-4 shrink-0 text-zinc-600 dark:text-zinc-300" aria-hidden="true" />
                    <span className="truncate text-sm font-medium text-zinc-900 dark:text-zinc-100">{a.nameBn}</span>
                  </span>
                  <StatusPill status={st.status} labelBn={st.labelBn} />
                </Link>
              </li>
            );
          })}
        </ul>
      </section>

      <section aria-labelledby="activity-title" className="space-y-2">
        <div className="flex items-center justify-between">
          <h2 id="activity-title" className="text-lg font-semibold text-zinc-950 dark:text-zinc-50">সাম্প্রতিক কার্যকলাপ</h2>
          <Link href="/activity" className="text-sm text-zinc-600 hover:underline dark:text-zinc-400">সব দেখুন →</Link>
        </div>
        {activityRows.length === 0 ? (
          <p className="text-sm text-zinc-600 dark:text-zinc-400">এখনো কোনো কার্যকলাপ নেই।</p>
        ) : (
          <ul className="divide-y divide-zinc-200 overflow-hidden rounded-2xl border border-zinc-200 bg-white dark:divide-zinc-800 dark:border-zinc-800 dark:bg-zinc-900">
            {activityRows.map((r, i) => {
              const to = activityHref(r.ref_type, r.ref_id, r.agent);
              const body = (
                <>
                  <span className="w-28 shrink-0 text-xs text-zinc-500">{formatTimeAgoBn(r.at, now)}</span>
                  <span className="shrink-0 font-medium">{agentName[r.agent] ?? (r.agent === "admin" ? "অ্যাডমিন" : r.agent)}</span>
                  <span className={`min-w-0 flex-1 truncate ${r.level === "error" ? "text-red-700 dark:text-red-300" : ""}`}>
                    {r.title || "—"}
                  </span>
                </>
              );
              return (
                <li key={`${r.at}-${i}`} className="text-sm text-zinc-800 dark:text-zinc-200">
                  {to ? (
                    <Link href={to} className="flex items-center gap-3 px-4 py-2.5 hover:bg-zinc-50 dark:hover:bg-zinc-800/60">
                      {body}
                    </Link>
                  ) : (
                    <div className="flex items-center gap-3 px-4 py-2.5">{body}</div>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
}

export default function OverviewPage() {
  return (
    <Suspense fallback={<PageSkeleton />}>
      <OverviewContent />
    </Suspense>
  );
}
