import type { SupabaseClient } from "@supabase/supabase-js";
import { AGENTS, agentSettingKey, type AgentKey } from "./agents";
import type { WorkerRunRow } from "./db-types";

export const RUN_COLUMNS = "id,worker,started_at,finished_at,status,stats,errors";

/** Recent runs grouped by agent (newest first) and each agent's on/off flag. */
export async function loadAgentOverview(supabase: SupabaseClient, maxRuns = 500) {
  const [runsRes, settingsRes] = await Promise.all([
    supabase.from("worker_runs").select(RUN_COLUMNS).order("started_at", { ascending: false }).limit(maxRuns),
    supabase.from("settings").select("key,value").like("key", "agent:%"),
  ]);
  const runs = (runsRes.data ?? []) as WorkerRunRow[];
  const flags = new Map((settingsRes.data ?? []).map((r) => [r.key as string, r.value]));
  const byAgent = new Map<AgentKey, WorkerRunRow[]>(AGENTS.map((a) => [a.key, []]));
  for (const run of runs) byAgent.get(run.worker as AgentKey)?.push(run);
  const enabled = (key: AgentKey) => key === "health" || flags.get(agentSettingKey(key)) !== false;
  return { byAgent, enabled, error: runsRes.error ?? settingsRes.error };
}
