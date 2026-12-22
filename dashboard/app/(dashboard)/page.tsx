import Link from "next/link";
import { Suspense } from "react";
import { Badge, runStatusTone } from "@/components/status-badge";
import { WORKER_NAMES, type WorkerRunRow } from "@/lib/db-types";
import {
  formatDateTimeBn,
  formatDuration,
  formatTimeAgoBn,
  getDhakaTodayStartIso,
  RUN_STATUS_LABELS,
  WORKER_LABELS,
} from "@/lib/format";
import { requireAdmin } from "@/lib/supabase/require-admin";

const PUBLISHER_STALE_MINUTES = 90;

async function OverviewContent() {
  const { supabase } = await requireAdmin();
  const now = new Date();
  const todayStartIso = getDhakaTodayStartIso(now);

  const [
    docsTodayRes,
    postsSentTodayRes,
    pendingPostsRes,
    pendingChangesRes,
    errorDocsTodayRes,
    failedPostsTodayRes,
    badRunsTodayRes,
    pausedRes,
    ...lastRunResponses
  ] = await Promise.all([
    supabase
      .from("documents")
      .select("*", { count: "exact", head: true })
      .gte("created_at", todayStartIso),
    supabase
      .from("posts")
      .select("*", { count: "exact", head: true })
      .eq("status", "posted")
      .gte("posted_at", todayStartIso),
    supabase
      .from("posts")
      .select("*", { count: "exact", head: true })
      .eq("status", "pending_approval"),
    supabase
      .from("changes")
      .select("*", { count: "exact", head: true })
      .eq("status", "pending"),
    supabase
      .from("documents")
      .select("*", { count: "exact", head: true })
      .eq("status", "error")
      .gte("updated_at", todayStartIso),
    supabase
      .from("posts")
      .select("*", { count: "exact", head: true })
      .eq("status", "failed")
      .gte("updated_at", todayStartIso),
    supabase
      .from("worker_runs")
      .select("*", { count: "exact", head: true })
      .in("status", ["failed", "partial"])
      .gte("started_at", todayStartIso),
    supabase.from("settings").select("value").eq("key", "paused").maybeSingle(),
    ...WORKER_NAMES.map((worker) =>
      supabase
        .from("worker_runs")
        .select("id,worker,started_at,finished_at,status,stats,errors")
        .eq("worker", worker)
        .order("started_at", { ascending: false })
        .limit(1)
        .maybeSingle(),
    ),
  ]);

  const docsToday = docsTodayRes.count ?? 0;
  const postsSentToday = postsSentTodayRes.count ?? 0;
  const pendingPosts = pendingPostsRes.count ?? 0;
  const pendingChanges = pendingChangesRes.count ?? 0;
  const errorDocsToday = errorDocsTodayRes.count ?? 0;
  const failedPostsToday = failedPostsTodayRes.count ?? 0;
  const badRunsToday = badRunsTodayRes.count ?? 0;
  const totalErrorsToday = errorDocsToday + failedPostsToday + badRunsToday;

  const isPaused = pausedRes.data?.value === true;

  const lastRuns = WORKER_NAMES.map((worker, idx) => ({
    worker,
    run: (lastRunResponses[idx]?.data as WorkerRunRow | null) ?? null,
  }));

  const publisherRun =
    lastRuns.find((entry) => entry.worker === "publisher")?.run ?? null;
  const publisherTimestamp =
    publisherRun?.finished_at ?? publisherRun?.started_at ?? null;
  const publisherAgeMinutes = publisherTimestamp
    ? (now.getTime() - new Date(publisherTimestamp).getTime()) / 60000
    : Infinity;
  const publisherStale = publisherAgeMinutes > PUBLISHER_STALE_MINUTES;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-zinc-950 dark:text-zinc-50">
          ওভারভিউ <span className="text-base font-normal text-zinc-500">(Overview)</span>
        </h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          আজকের কার্যক্রম ও সব ওয়ার্কারের সর্বশেষ অবস্থা (Asia/Dhaka সময় অনুযায়ী)।
        </p>
      </div>

      {/* Warning banners */}
      {(publisherStale || isPaused) && (
        <div className="space-y-3">
          {publisherStale && (
            <div
              role="alert"
              className="flex flex-col gap-2 rounded-2xl border border-red-300 bg-red-50 p-4 text-sm text-red-950 sm:flex-row sm:items-center sm:justify-between dark:border-red-900 dark:bg-red-950/60 dark:text-red-100"
            >
              <div>
                <p className="font-semibold">বট চলছে না?</p>
                <p className="mt-0.5 text-red-800 dark:text-red-200/90">
                  {publisherTimestamp
                    ? `শেষ publisher রান হয়েছে ${formatTimeAgoBn(publisherTimestamp, now)} (${formatDateTimeBn(publisherTimestamp)}), যা ৯০ মিনিটের বেশি পুরনো।`
                    : "এখনো কোনো publisher রান রেকর্ড হয়নি।"}
                </p>
              </div>
              <Link
                href="/workers?worker=publisher"
                className="shrink-0 rounded-lg bg-red-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-red-800"
              >
                ওয়ার্কার লগ দেখুন →
              </Link>
            </div>
          )}

          {isPaused && (
            <div
              role="alert"
              className="flex flex-col gap-2 rounded-2xl border border-red-300 bg-red-50 p-4 text-sm text-red-950 sm:flex-row sm:items-center sm:justify-between dark:border-red-900 dark:bg-red-950/60 dark:text-red-100"
            >
              <div>
                <p className="font-semibold">অটো-পোস্ট পজ করা আছে (Paused)</p>
                <p className="mt-0.5 text-red-800 dark:text-red-200/90">
                  নতুন পোস্ট স্বয়ংক্রিয়ভাবে চ্যানেলে যাবে না; সব পোস্ট অনুমোদনের অপেক্ষায় জমা থাকবে।
                </p>
              </div>
              <Link
                href="/settings"
                className="shrink-0 rounded-lg bg-red-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-red-800"
              >
                সেটিংস খুলুন →
              </Link>
            </div>
          )}
        </div>
      )}

      {/* Today's counts */}
      <section aria-label="আজকের পরিসংখ্যান">
        <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
          <Link
            href="/documents"
            className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-xs transition hover:border-zinc-300 dark:border-zinc-800 dark:bg-zinc-900 dark:hover:border-zinc-700"
          >
            <p className="text-xs font-medium text-zinc-500 dark:text-zinc-400">
              নতুন ডকুমেন্ট (আজ)
            </p>
            <p className="mt-2 text-3xl font-semibold tracking-tight text-zinc-950 dark:text-zinc-50">
              {docsToday}
            </p>
            <p className="mt-1 text-xs text-zinc-500">New documents</p>
          </Link>

          <Link
            href="/posts?status=posted"
            className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-xs transition hover:border-zinc-300 dark:border-zinc-800 dark:bg-zinc-900 dark:hover:border-zinc-700"
          >
            <p className="text-xs font-medium text-zinc-500 dark:text-zinc-400">
              পাঠানো পোস্ট (আজ)
            </p>
            <p className="mt-2 text-3xl font-semibold tracking-tight text-emerald-700 dark:text-emerald-400">
              {postsSentToday}
            </p>
            <p className="mt-1 text-xs text-zinc-500">Posts sent today</p>
          </Link>

          <Link
            href="/posts?status=pending_approval"
            className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-xs transition hover:border-zinc-300 dark:border-zinc-800 dark:bg-zinc-900 dark:hover:border-zinc-700"
          >
            <p className="text-xs font-medium text-zinc-500 dark:text-zinc-400">
              অনুমোদনের অপেক্ষায়
            </p>
            <p className="mt-2 text-3xl font-semibold tracking-tight text-amber-600 dark:text-amber-400">
              {pendingPosts}
            </p>
            <p className="mt-1 text-xs text-zinc-500">
              Pending posts · {pendingChanges} পরিবর্তন বাকি
            </p>
          </Link>

          <Link
            href="/workers?status=failed"
            className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-xs transition hover:border-zinc-300 dark:border-zinc-800 dark:bg-zinc-900 dark:hover:border-zinc-700"
          >
            <p className="text-xs font-medium text-zinc-500 dark:text-zinc-400">
              ত্রুটি / এরর (আজ)
            </p>
            <p
              className={`mt-2 text-3xl font-semibold tracking-tight ${
                totalErrorsToday > 0
                  ? "text-red-600 dark:text-red-400"
                  : "text-zinc-950 dark:text-zinc-50"
              }`}
            >
              {totalErrorsToday}
            </p>
            <p className="mt-1 text-xs text-zinc-500">
              রান {badRunsToday} · ডক {errorDocsToday} · পোস্ট {failedPostsToday}
            </p>
          </Link>
        </div>
      </section>

      {/* Last run per worker */}
      <section className="rounded-2xl border border-zinc-200 bg-white shadow-xs dark:border-zinc-800 dark:bg-zinc-900">
        <div className="flex items-center justify-between border-b border-zinc-200 px-5 py-4 dark:border-zinc-800">
          <div>
            <h2 className="text-base font-semibold text-zinc-950 dark:text-zinc-50">
              ওয়ার্কারদের সর্বশেষ রান (Last run per worker)
            </h2>
            <p className="text-xs text-zinc-500 dark:text-zinc-400">
              প্রতি ৩০ মিনিটে GitHub Actions থেকে ধারাবাহিকভাবে চলে।
            </p>
          </div>
          <Link
            href="/workers"
            className="text-xs font-medium text-zinc-700 underline underline-offset-4 hover:text-zinc-950 dark:text-zinc-300 dark:hover:text-white"
          >
            সব রান দেখুন →
          </Link>
        </div>

        <div className="divide-y divide-zinc-200 dark:divide-zinc-800">
          {lastRuns.map(({ worker, run }) => (
            <div
              key={worker}
              className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <Link
                    href={`/workers?worker=${worker}`}
                    className="font-medium text-zinc-950 hover:underline dark:text-zinc-50"
                  >
                    {WORKER_LABELS[worker]}
                  </Link>
                  {run ? (
                    <Badge tone={runStatusTone(run.status)}>
                      {RUN_STATUS_LABELS[run.status] ?? run.status}
                    </Badge>
                  ) : (
                    <Badge tone="neutral">কোনো রান নেই</Badge>
                  )}
                </div>

                {run ? (
                  <p className="mt-1 text-xs text-zinc-500 dark:text-zinc-400">
                    শুরু: {formatDateTimeBn(run.started_at)} · সময়কাল:{" "}
                    {formatDuration(run.started_at, run.finished_at)}
                    {Array.isArray(run.errors) && run.errors.length > 0 && (
                      <span className="ml-2 font-medium text-red-600 dark:text-red-400">
                        · {run.errors.length}টি এরর
                      </span>
                    )}
                  </p>
                ) : (
                  <p className="mt-1 text-xs text-zinc-500 dark:text-zinc-400">
                    এখনো কোনো রান রেকর্ড হয়নি।
                  </p>
                )}
              </div>

              <div className="shrink-0 text-left sm:text-right">
                <p className="text-sm font-medium text-zinc-900 dark:text-zinc-100">
                  {run
                    ? formatTimeAgoBn(run.finished_at ?? run.started_at, now)
                    : "—"}
                </p>
                {run?.stats && Object.keys(run.stats).length > 0 && (
                  <p className="mt-0.5 max-w-xs truncate font-mono text-[11px] text-zinc-500 dark:text-zinc-400">
                    {Object.entries(run.stats)
                      .slice(0, 4)
                      .map(([k, v]) => `${k}=${String(v)}`)
                      .join(" · ")}
                  </p>
                )}
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}

export default function OverviewPage() {
  return (
    <Suspense
      fallback={
        <div className="space-y-4">
          <div className="h-8 w-48 animate-pulse rounded bg-zinc-200 dark:bg-zinc-800" />
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            {[1, 2, 3, 4].map((i) => (
              <div
                key={i}
                className="h-28 animate-pulse rounded-2xl bg-zinc-200/70 dark:bg-zinc-800/70"
              />
            ))}
          </div>
          <div className="h-64 animate-pulse rounded-2xl bg-zinc-200/70 dark:bg-zinc-800/70" />
        </div>
      }
    >
      <OverviewContent />
    </Suspense>
  );
}
