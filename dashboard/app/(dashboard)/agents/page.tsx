import { Suspense } from "react";
import { PageSkeleton } from "@/components/page-skeleton";
import { AGENTS } from "@/lib/agents";
import { loadAgentOverview } from "@/lib/agent-data";
import { runNowConfigured } from "@/lib/run-now-config";
import { requireAdmin } from "@/lib/supabase/require-admin";
import { AgentCard } from "./agent-card";
import { RunNowButton } from "./run-now-button";

async function AgentsContent() {
  const { supabase } = await requireAdmin();
  const { byAgent, enabled, error } = await loadAgentOverview(supabase);
  const now = new Date();

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-zinc-950 dark:text-zinc-50">
          এজেন্ট <span className="text-base font-normal text-zinc-500">(Agents)</span>
        </h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          বট একটাই, কাজ ভাগ করা সাতজন এজেন্টে। প্রতিটির অবস্থা, শেষ কাজ আর চালু/বন্ধ এখান থেকে।
        </p>
      </div>
        {runNowConfigured() && <RunNowButton />}
      </div>
      {error && (
        <p role="alert" className="rounded-xl bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950/50 dark:text-red-300">
          ডেটা আনতে সমস্যা: {error.message}
        </p>
      )}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {AGENTS.map((agent) => (
          <AgentCard
            key={agent.key}
            agent={agent}
            runs={byAgent.get(agent.key) ?? []}
            enabled={enabled(agent.key)}
            now={now}
          />
        ))}
      </div>
    </div>
  );
}

export default function AgentsPage() {
  return (
    <Suspense fallback={<PageSkeleton />}>
      <AgentsContent />
    </Suspense>
  );
}
