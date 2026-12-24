import Link from "next/link";
import { StatusPill } from "@/components/status-pill";
import { agentSettingKey, agentStatus, type AgentMeta } from "@/lib/agents";
import type { WorkerRunRow } from "@/lib/db-types";
import { formatTimeAgoBn } from "@/lib/format";
import { AgentToggle } from "./agent-toggle";
import { RunStrip } from "./run-strip";

export function AgentCard({
  agent,
  runs,
  enabled,
  now,
}: {
  agent: AgentMeta;
  runs: WorkerRunRow[];
  enabled: boolean;
  now: Date;
}) {
  const { status, labelBn } = agentStatus(runs, enabled);
  const last = runs.find((r) => r.status !== "skipped" && r.status !== "running");
  const lastError = runs.find((r) => r.errors?.length)?.errors[0];
  const Icon = agent.icon;

  return (
    <article className="flex flex-col gap-3 rounded-2xl border border-zinc-200 bg-white p-4 shadow-xs dark:border-zinc-800 dark:bg-zinc-900">
      <div className="flex items-start justify-between gap-3">
        <Link
          href={`/agents/${agent.key}`}
          className="group flex min-w-0 items-start gap-3 rounded-lg focus-visible:outline-2 focus-visible:outline-zinc-900 dark:focus-visible:outline-zinc-100"
        >
          <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-zinc-100 dark:bg-zinc-800">
            <Icon className="size-5 text-zinc-700 dark:text-zinc-200" aria-hidden="true" />
          </span>
          <span className="min-w-0">
            <span className="block font-semibold text-zinc-950 group-hover:underline dark:text-zinc-50">
              {agent.nameBn}
            </span>
            <span className="block text-sm text-zinc-600 dark:text-zinc-400">{agent.roleBn}</span>
          </span>
        </Link>
        {agent.canDisable && (
          <AgentToggle
            settingKey={agentSettingKey(agent.key)}
            nameBn={agent.nameBn}
            initialEnabled={enabled}
            confirmOffBn={
              agent.key === "publisher"
                ? "প্রকাশক বন্ধ করলে চ্যানেলে পোস্ট, আপনার কাছে অ্যালার্ট আর অনুমোদনের মেসেজ — কিছুই যাবে না। শুধু চ্যানেল পোস্ট থামাতে চাইলে সেটিংসে অটো-পোস্ট পজ করুন। তবুও বন্ধ করবেন?"
                : undefined
            }
          />
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2 text-sm">
        <StatusPill status={status} labelBn={labelBn} />
        <span className="text-zinc-600 dark:text-zinc-400">
          শেষ চলেছে: {formatTimeAgoBn(last?.started_at, now)}
        </span>
      </div>

      {last && (
        <dl className="grid grid-cols-2 gap-2">
          {agent.highlights.map((h) => (
            <div key={h.key} className="rounded-lg bg-zinc-50 px-3 py-2 dark:bg-zinc-950">
              <dt className="text-xs text-zinc-500 dark:text-zinc-400">{h.labelBn}</dt>
              <dd className="font-mono text-lg font-semibold text-zinc-950 dark:text-zinc-50">
                {String(last.stats?.[h.key] ?? 0)}
              </dd>
            </div>
          ))}
        </dl>
      )}

      <RunStrip runs={runs} now={now} />

      {lastError && (
        <p className="truncate rounded-lg bg-red-50 px-3 py-2 font-mono text-xs text-red-800 dark:bg-red-950/50 dark:text-red-300" title={lastError}>
          {lastError}
        </p>
      )}
    </article>
  );
}
