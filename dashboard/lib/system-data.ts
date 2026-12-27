import type { SupabaseClient } from "@supabase/supabase-js";
import { loadAgentOverview } from "./agent-data";
import { CRON_DEGRADED_MIN } from "./agents";
import { configToForm } from "./app-control";
import type { ServiceHealthRow } from "./db-types";
import type { PublicSiteStatus, SourceHealth, SystemData } from "./system-status";

export interface Queue {
  pendingPosts: number;
  pendingChanges: number;
  scheduledPosts: number;
  unreadDocuments: number;
  reviewDocuments: number;
  liveNotices: number;
}

const SITE_CHECK_MS = 60_000;
let siteCheck: { at: number; status: PublicSiteStatus } | null = null;

/** Asks the public site for its settings, at most once a minute; it answers `null` when it cannot read the database. */
export async function checkPublicSite(now: Date, base = process.env.PUBLIC_SITE_URL): Promise<PublicSiteStatus> {
  if (!base) return "not_set";
  if (siteCheck && now.getTime() - siteCheck.at < SITE_CHECK_MS) return siteCheck.status;
  let status: PublicSiteStatus = "unreachable";
  try {
    const resp = await fetch(new URL("/app-state", base), { cache: "no-store", signal: AbortSignal.timeout(4000) });
    if (resp.ok) status = (await resp.json()) === null ? "no_data" : "ok";
  } catch {
    // stays unreachable
  }
  siteCheck = { at: now.getTime(), status };
  return status;
}

export async function loadSystem(supabase: SupabaseClient, now: Date): Promise<{ system: SystemData; queue: Queue }> {
  const before = (minutes: number) => new Date(now.getTime() - minutes * 60_000).toISOString();
  const count = (table: string) => supabase.from(table).select("id", { count: "exact", head: true });
  // documents.status is closed to this login (the table is partly public), so ask the admin-only function.
  const documents = (status: string) =>
    supabase
      .rpc("admin_documents_page", { p_status: status, p_offset: 0, p_limit: 1 })
      .then(({ data, error }) => ({ count: (data as { total: number } | null)?.total ?? 0, error }));

  const [overview, publicSite, health, sources, settings, overdue, stuck, failed, extra, ...queue] = await Promise.all([
    loadAgentOverview(supabase, 70), // about ten cycles
    checkPublicSite(now),
    supabase.from("service_health").select("service,status,detail,latency_ms,checked_at"),
    supabase.from("sources").select("id,name,enabled,fail_count,last_error,last_success_at").order("fail_count", { ascending: false }),
    supabase.from("settings").select("key,value").in("key", ["paused", "public_app", "extra_posts"]),
    count("posts").eq("status", "scheduled").lt("scheduled_for", before(CRON_DEGRADED_MIN)),
    count("posts").eq("status", "sending").lt("updated_at", before(30)),
    count("posts").eq("status", "failed").gte("updated_at", before(24 * 60)),
    count("extra_posts").eq("status", "approved").is("used_at", null),
    count("posts").eq("status", "pending_approval"),
    count("changes").eq("status", "pending"),
    count("posts").eq("status", "scheduled"),
    documents("fetched"),
    documents("needs_review"),
    count("announcements")
      .eq("active", true)
      .lte("starts_at", now.toISOString())
      .or(`ends_at.is.null,ends_at.gt.${now.toISOString()}`),
  ]);

  const setting = new Map((settings.data ?? []).map((r) => [r.key as string, r.value as unknown]));
  const app = configToForm(setting.get("public_app"));
  const readErrors = [overview, health, sources, settings, overdue, stuck, failed, extra, ...queue].flatMap((r) =>
    r.error ? [r.error.message || "ডেটাবেজ থেকে উত্তর আসেনি"] : [],
  );
  const [pendingPosts, pendingChanges, scheduledPosts, unreadDocuments, reviewDocuments, liveNotices] = queue.map((r) => r.count ?? 0);

  return {
    system: {
      byAgent: overview.byAgent,
      enabled: overview.enabled,
      health: (health.data ?? []) as ServiceHealthRow[],
      sources: (sources.data ?? []) as SourceHealth[],
      paused: setting.get("paused") === true,
      maintenance: app.maintenance,
      hiddenParts: app.hidden.length,
      overduePosts: overdue.count ?? 0,
      stuckPosts: stuck.count ?? 0,
      failedPosts: failed.count ?? 0,
      extraOff: setting.get("extra_posts") === false,
      extraLeft: extra.count ?? 0,
      publicSite,
      readErrors: [...new Set(readErrors)],
    },
    queue: { pendingPosts, pendingChanges, scheduledPosts, unreadDocuments, reviewDocuments, liveNotices },
  };
}
