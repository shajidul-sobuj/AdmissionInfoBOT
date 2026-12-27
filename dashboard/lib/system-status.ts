import {
  AGENTS,
  SERVICE_GROUPS,
  SERVICE_LABELS,
  agentStatus,
  cronStatus,
  healthFreshness,
  type AgentKey,
  type AgentMeta,
} from "./agents";
import type { RunStatus, ServiceHealthRow, SourceRow, WorkerRunRow } from "./db-types";
import { formatTimeAgoBn } from "./format";

export type PublicSiteStatus = "ok" | "no_data" | "unreachable" | "not_set";
export type SourceHealth = Pick<SourceRow, "id" | "name" | "enabled" | "fail_count" | "last_error" | "last_success_at">;

export interface SystemData {
  /** Runs per agent, newest first. */
  byAgent: Map<AgentKey, WorkerRunRow[]>;
  enabled: (key: AgentKey) => boolean;
  health: ServiceHealthRow[];
  sources: SourceHealth[];
  paused: boolean;
  maintenance: boolean;
  hiddenParts: number;
  /** Scheduled posts whose time has passed. */
  overduePosts: number;
  /** Posts left half-sent. */
  stuckPosts: number;
  /** In the last 24 hours. */
  failedPosts: number;
  /** Motivation, tips and practice questions: switched off, and how many approved ones are left. */
  extraOff: boolean;
  extraLeft: number;
  publicSite: PublicSiteStatus;
  /** What could not be read; the rest of the data is then incomplete. */
  readErrors: string[];
}

export interface Issue {
  key: string;
  level: "error" | "warn" | "info";
  title: string;
  detail: string;
  href: string;
}

/** Below this many approved extra posts the admin is told to approve more. */
const EXTRA_LOW = 5;
const LEVEL_ORDER = { error: 0, warn: 1, info: 2 };
/** The same limit after which the bot alerts about a source (SOURCE_FAIL_ALERT_THRESHOLD). */
const SOURCE_FAIL_LIMIT = 3;
const RUN_STALE_MS = 30 * 60_000;
/** An enabled source this far behind the others is being skipped. */
const SOURCE_OLD_MS = 6 * 3600_000;
/** Services the bot checks itself, unlike the two worked out here. */
const CHECKED_SERVICES = SERVICE_GROUPS.flatMap((g) => g.services).filter((s) => s !== "cron" && s !== "public-site");
/** Counts that make a run "partial" (_PARTIAL_COUNT_KEYS in workers.py). */
const PARTIAL_LABELS: Record<string, string> = {
  sources_failed: "ব্যর্থ সোর্স",
  failed: "ব্যর্থ",
  errors: "ত্রুটি",
  needs_review: "রিভিউ দরকার",
  channel_unavailable: "চ্যানেলে পাঠানো যায়নি",
  retry_later: "পরে আবার চেষ্টা হবে",
};

const runIsStale = (r: WorkerRunRow, now: Date) =>
  r.status === "running" && now.getTime() - new Date(r.started_at).getTime() >= RUN_STALE_MS;

/** Why an agent is not "ok": the error among the runs that were judged, else what its last run left undone. */
function agentReason(runs: WorkerRunRow[]): string {
  const judged = runs.filter((r) => r.status !== "skipped" && r.status !== "running").slice(0, 3);
  if (judged[0]?.status === "partial") {
    const left = Object.entries(PARTIAL_LABELS).filter(([k]) => Number(judged[0].stats?.[k]) > 0);
    if (left.length > 0) return left.map(([k, label]) => `${label}: ${judged[0].stats[k]}`).join(", ");
  }
  const error = judged.find((r) => r.status === "failed")?.errors?.[0];
  return error ?? "শেষ রান পুরো শেষ হয়নি। বিস্তারিত দেখুন।";
}

export function lastStartedAt(byAgent: SystemData["byAgent"]): string | null {
  return [...byAgent.values()].flatMap((runs) => runs.slice(0, 1).map((r) => r.started_at)).sort().at(-1) ?? null;
}

export function findIssues(d: SystemData, now: Date): Issue[] {
  const issues: Issue[] = [];
  const add = (key: string, level: Issue["level"], title: string, detail: string, href: string) =>
    issues.push({ key, level, title, detail, href });

  if (d.readErrors.length > 0) {
    add("read", "error", "কিছু তথ্য পড়া যায়নি, তাই এই তালিকা অসম্পূর্ণ", d.readErrors.join(" · "), "/health");
  }

  const last = lastStartedAt(d.byAgent);
  const cron = cronStatus(last, now);
  if (cron !== "ok") {
    add(
      "cron",
      cron === "down" ? "error" : "warn",
      last ? `বট শেষ চলেছে ${formatTimeAgoBn(last, now)}` : "বট এখনো একবারও চলেনি",
      "প্রতি ৩০ মিনিটে চলার কথা। বেশি দেরি হলে GitHub Actions থেকে চালান।",
      "/agents",
    );
  }

  if (d.byAgent.get("publisher")?.[0]?.stats?.dry_run === true) {
    add("dry-run", "warn", "শেষ রানটা ছিল পরীক্ষামূলক (dry run)", "এতে টেলিগ্রামে কিছুই যায় না। আসল রানে dry_run ঘরে টিক দেবেন না।", "/agents/publisher");
  }

  if (d.publicSite === "no_data") {
    add("public-site", "error", "পাবলিক ওয়েবসাইটে তথ্য আসছে না", "সাইট খুলছে, কিন্তু ডেটাবেজ পড়তে পারছে না। Vercel-এর Environment Variables দেখুন।", "/health");
  } else if (d.publicSite === "unreachable") {
    add("public-site", "error", "পাবলিক ওয়েবসাইট খুলছে না", "সাইট থেকে ঠিক উত্তর আসেনি।", "/health");
  }

  const byService = new Map(d.health.map((h) => [h.service, h]));
  for (const service of CHECKED_SERVICES) {
    const h = byService.get(service);
    const status = h ? healthFreshness(h.status, h.checked_at, now) : "unknown";
    // When the bot has not run, every check is old; that is said once, above.
    if (status === "unknown" && cron === "ok") {
      add(`service-${service}`, "warn", `${SERVICE_LABELS[service]}: অবস্থা জানা যায়নি`, h?.detail ?? "শেষ রানে চেক হয়নি।", "/health");
    }
    if (h && (status === "down" || status === "degraded")) {
      add(`service-${h.service}`, status === "down" ? "error" : "warn", `${SERVICE_LABELS[h.service] ?? h.service}: সমস্যা`, h.detail ?? "", "/health");
    }
  }

  const failing = d.sources.filter((s) => s.enabled && s.fail_count > 0);
  for (const agent of AGENTS) {
    const runs = d.byAgent.get(agent.key) ?? [];
    const { status, labelBn } = agentStatus(runs, d.enabled(agent.key));
    // Failing sources make every collector run "partial"; they are listed by name below.
    if (agent.key === "collector" && status === "degraded" && failing.length > 0) continue;
    if (status !== "down" && status !== "degraded" && status !== "quota") continue;
    add(
      `agent-${agent.key}`,
      status === "down" ? "error" : status === "degraded" ? "warn" : "info",
      `${agent.nameBn}: ${labelBn}`,
      status === "quota" ? "ফ্রি AI সীমা শেষ হয়েছিল, নিজে থেকেই আবার চলবে।" : agentReason(runs),
      `/agents/${agent.key}`,
    );
  }

  if (d.failedPosts > 0) add("failed-posts", "error", `${d.failedPosts}টি পোস্ট পাঠানো যায়নি, বা গেছে কি না নিশ্চিত নয়`, "আবার পাঠানোর আগে চ্যানেলে দেখে নিন।", "/posts?status=failed");
  if (d.stuckPosts > 0) add("stuck-posts", "error", `${d.stuckPosts}টি পোস্ট পাঠানোর মাঝপথে আটকে আছে`, "চ্যানেলে গেছে কি না দেখে নিন।", "/posts");
  if (d.overduePosts > 0 && !d.paused && d.enabled("publisher")) {
    const limited = Number(d.byAgent.get("publisher")?.[0]?.stats?.skipped_rate_limit) > 0;
    add(
      "overdue",
      limited ? "info" : "warn",
      `${d.overduePosts}টি পোস্টের সময় পেরিয়ে গেছে`,
      limited ? "ঘণ্টায় পোস্টের সীমা আছে, তাই ধাপে ধাপে যাচ্ছে।" : "বট চললে চ্যানেলে যাবে।",
      "/posts?status=scheduled",
    );
  }

  for (const s of failing.filter((s) => s.fail_count >= SOURCE_FAIL_LIMIT)) {
    add(`source-${s.id}`, "warn", `সোর্স কাজ করছে না: ${s.name}`, `পরপর ${s.fail_count} বার ব্যর্থ। ${s.last_error ?? ""}`.trim(), "/sources");
  }
  const few = failing.filter((s) => s.fail_count < SOURCE_FAIL_LIMIT);
  if (few.length > 0) add("sources-few", "info", `${few.length}টি সোর্স শেষবার পড়া যায়নি, আবার চেষ্টা হবে`, few.map((s) => s.name).join(", "), "/sources");

  if (!d.extraOff && d.extraLeft < EXTRA_LOW) {
    add("extra-left", "info", `মোটিভেশন ও টিপস পোস্ট আছে ${d.extraLeft}টি`, "আরও অনুমোদন করুন, না হলে এগুলো যাওয়া বন্ধ হয়ে যাবে।", "/extra-posts");
  }

  const newest = Math.max(...d.sources.map((s) => (s.last_success_at ? Date.parse(s.last_success_at) : 0)));
  const old = d.sources.filter(
    (s) => s.enabled && s.fail_count === 0 && newest - (s.last_success_at ? Date.parse(s.last_success_at) : 0) > SOURCE_OLD_MS,
  );
  if (old.length > 0) add("sources-old", "info", `${old.length}টি সোর্স অনেকক্ষণ পড়া হয়নি`, old.map((s) => s.name).join(", "), "/sources");

  return issues.sort((a, b) => LEVEL_ORDER[a.level] - LEVEL_ORDER[b.level]);
}

export function offItems(d: SystemData): { label: string; href: string }[] {
  const off: { label: string; href: string }[] = [];
  if (d.paused) off.push({ label: "অটো-পোস্ট (পজ করা)", href: "/settings" });
  if (d.extraOff) off.push({ label: "মোটিভেশন ও টিপস পোস্ট", href: "/extra-posts" });
  if (d.maintenance) off.push({ label: "পুরো পাবলিক অ্যাপ (রক্ষণাবেক্ষণ মোড)", href: "/public-app" });
  for (const a of AGENTS) if (!d.enabled(a.key)) off.push({ label: `এজেন্ট: ${a.nameBn}`, href: "/agents" });
  if (d.hiddenParts > 0) off.push({ label: `পাবলিক অ্যাপের ${d.hiddenParts}টি অংশ লুকানো`, href: "/public-app" });
  for (const s of d.sources) if (!s.enabled) off.push({ label: `সোর্স: ${s.name}`, href: "/sources" });
  return off;
}

export type StepState = RunStatus | "waiting";

/** The newest cycle, agent by agent. "waiting" means that agent has not started in this cycle yet. */
export function currentCycle(byAgent: SystemData["byAgent"], enabled: SystemData["enabled"], now: Date) {
  const cycleStart = byAgent.get("health")?.[0]?.started_at ?? "";
  const steps: { agent: AgentMeta; state: StepState }[] = AGENTS.map((agent) => {
    const run = byAgent.get(agent.key)?.[0];
    if (!enabled(agent.key)) return { agent, state: "skipped" };
    if (!run || run.started_at < cycleStart) return { agent, state: "waiting" };
    return { agent, state: runIsStale(run, now) ? "failed" : run.status };
  });
  // A run killed half-way stays "running" until the next cycle marks it failed.
  const running =
    [...byAgent.values()]
      .flatMap((runs) => runs.slice(0, 1))
      .find((r) => r.status === "running" && !runIsStale(r, now)) ?? null;
  return { steps, running };
}

/** The next time in .github/workflows/workers.yml ("7,37 * * * *"). GitHub may start later. */
export function nextRunAt(now: Date): Date {
  const next = new Date(now);
  next.setUTCSeconds(0, 0);
  const minute = now.getUTCMinutes();
  next.setUTCMinutes(minute < 7 ? 7 : minute < 37 ? 37 : 67);
  return next;
}

