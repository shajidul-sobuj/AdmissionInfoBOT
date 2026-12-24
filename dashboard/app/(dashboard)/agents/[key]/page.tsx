import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { PageSkeleton } from "@/components/page-skeleton";
import { Pagination } from "@/components/pagination";
import { Badge, runStatusTone } from "@/components/status-badge";
import { StatusPill } from "@/components/status-pill";
import { RUN_COLUMNS } from "@/lib/agent-data";
import { AGENTS, agentSettingKey, agentStatus, isAgentKey } from "@/lib/agents";
import type { WorkerRunRow } from "@/lib/db-types";
import { formatDateTimeBn, formatDuration, parsePageParam, RUN_STATUS_LABELS } from "@/lib/format";
import { requireAdmin } from "@/lib/supabase/require-admin";
import { AgentToggle } from "../agent-toggle";

const DETAIL_PAGE_SIZE = 25;

type Props = {
  params: Promise<{ key: string }>;
  searchParams: Promise<{ page?: string | string[] }>;
};

async function AgentDetail({ params, searchParams }: Props) {
  const { supabase } = await requireAdmin();
  const { key } = await params;
  if (!isAgentKey(key)) notFound();
  const agent = AGENTS.find((a) => a.key === key)!;
  const page = parsePageParam((await searchParams).page);
  const from = (page - 1) * DETAIL_PAGE_SIZE;

  const [runsRes, flagRes] = await Promise.all([
    supabase
      .from("worker_runs")
      .select(RUN_COLUMNS, { count: "exact" })
      .eq("worker", key)
      .order("started_at", { ascending: false })
      .range(from, from + DETAIL_PAGE_SIZE - 1),
    supabase.from("settings").select("value").eq("key", agentSettingKey(key)).maybeSingle(),
  ]);
  const runs = (runsRes.data ?? []) as WorkerRunRow[];
  const enabled = key === "health" || flagRes.data?.value !== false;
  const { status, labelBn } = agentStatus(page === 1 ? runs : [], enabled);
  const Icon = agent.icon;

  return (
    <div className="space-y-5">
      <Link href="/agents" className="text-sm text-zinc-600 hover:underline dark:text-zinc-400">
        ← সব এজেন্ট
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-4 rounded-2xl border border-zinc-200 bg-white p-5 dark:border-zinc-800 dark:bg-zinc-900">
        <div className="flex items-start gap-3">
          <span className="flex size-12 items-center justify-center rounded-xl bg-zinc-100 dark:bg-zinc-800">
            <Icon className="size-6 text-zinc-700 dark:text-zinc-200" aria-hidden="true" />
          </span>
          <div>
            <h1 className="text-2xl font-semibold text-zinc-950 dark:text-zinc-50">{agent.nameBn}</h1>
            <p className="text-sm text-zinc-600 dark:text-zinc-400">{agent.roleBn}</p>
            {page === 1 && (
              <div className="mt-2">
                <StatusPill status={status} labelBn={labelBn} />
              </div>
            )}
          </div>
        </div>
        {agent.canDisable && (
          <AgentToggle
            settingKey={agentSettingKey(key)}
            nameBn={agent.nameBn}
            initialEnabled={enabled}
            confirmOffBn={
              key === "publisher" ? "প্রকাশক বন্ধ করলে চ্যানেলে পোস্ট, আপনার কাছে অ্যালার্ট আর অনুমোদনের মেসেজ — কিছুই যাবে না। শুধু চ্যানেল পোস্ট থামাতে চাইলে সেটিংসে অটো-পোস্ট পজ করুন। তবুও বন্ধ করবেন?" : undefined
            }
          />
        )}
      </div>

      {runsRes.error && (
        <p role="alert" className="rounded-xl bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950/50 dark:text-red-300">
          ডেটা আনতে সমস্যা: {runsRes.error.message}
        </p>
      )}

      <section aria-labelledby="runs-title" className="space-y-3">
        <h2 id="runs-title" className="text-lg font-semibold text-zinc-950 dark:text-zinc-50">
          রান হিস্ট্রি
        </h2>
        {runs.length === 0 ? (
          <p className="text-sm text-zinc-600 dark:text-zinc-400">এখনো কোনো রান নেই।</p>
        ) : (
          <ul className="space-y-2">
            {runs.map((run) => (
              <li
                key={run.id}
                className="rounded-xl border border-zinc-200 bg-white p-3 dark:border-zinc-800 dark:bg-zinc-900"
              >
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <Badge tone={runStatusTone(run.status)}>{RUN_STATUS_LABELS[run.status] ?? run.status}</Badge>
                  <span className="text-zinc-700 dark:text-zinc-300">{formatDateTimeBn(run.started_at)}</span>
                  <span className="font-mono text-xs text-zinc-500">
                    {formatDuration(run.started_at, run.finished_at)}
                  </span>
                </div>
                {Object.keys(run.stats ?? {}).length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {Object.entries(run.stats).map(([k, v]) => (
                      <span
                        key={k}
                        className="rounded-md bg-zinc-100 px-2 py-0.5 font-mono text-xs text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300"
                      >
                        {k}: {typeof v === "object" ? JSON.stringify(v) : String(v)}
                      </span>
                    ))}
                  </div>
                )}
                {run.errors?.length > 0 && (
                  <ul className="mt-2 space-y-1">
                    {run.errors.map((e, i) => (
                      <li
                        key={i}
                        className="rounded-md bg-red-50 px-2 py-1 font-mono text-xs break-words text-red-800 dark:bg-red-950/50 dark:text-red-300"
                      >
                        {e}
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ul>
        )}
        <Pagination
          basePath={`/agents/${key}`}
          page={page}
          totalCount={runsRes.count ?? 0}
          pageSize={DETAIL_PAGE_SIZE}
        />
      </section>
    </div>
  );
}

export default function AgentDetailPage(props: Props) {
  return (
    <Suspense fallback={<PageSkeleton />}>
      <AgentDetail {...props} />
    </Suspense>
  );
}
