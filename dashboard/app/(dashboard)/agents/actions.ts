"use server";

import { buildDispatchRequest } from "@/lib/github-dispatch";
import { requireAdmin } from "@/lib/supabase/require-admin";

export type RunNowResult = { ok: true } | { ok: false; reason: string };

const MIN_GAP_MS = 5 * 60_000;

export async function runNow(): Promise<RunNowResult> {
  const { supabase } = await requireAdmin();
  const repo = process.env.GITHUB_REPO;
  const token = process.env.GITHUB_DISPATCH_TOKEN;
  if (!repo || !token) return { ok: false, reason: "not_configured" };

  const { data } = await supabase
    .from("worker_runs")
    .select("started_at")
    .order("started_at", { ascending: false })
    .limit(1);
  const last = data?.[0]?.started_at as string | undefined;
  if (last && Date.now() - new Date(last).getTime() < MIN_GAP_MS) {
    return { ok: false, reason: "too_soon" };
  }

  try {
    const { url, init } = buildDispatchRequest(repo, token);
    const resp = await fetch(url, { ...init, cache: "no-store" });
    return resp.status === 204 ? { ok: true } : { ok: false, reason: `github_${resp.status}` };
  } catch {
    return { ok: false, reason: "network" };
  }
}
