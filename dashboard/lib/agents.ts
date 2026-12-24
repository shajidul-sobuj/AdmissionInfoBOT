import {
  AlarmClock,
  Brain,
  HeartPulse,
  Megaphone,
  PenLine,
  Search,
  Trash2,
  type LucideIcon,
} from "lucide-react";
import type { WorkerRunRow } from "./db-types";

export type HealthStatus = "ok" | "degraded" | "down" | "unknown";
/** "quota": the last run stopped early only because the free AI limit ran out; the rest wait for the next run. */
export type AgentStatus = HealthStatus | "off" | "quota";

export const AGENT_KEYS = [
  "health",
  "collector",
  "analyst",
  "editor",
  "reminder",
  "publisher",
  "cleanup",
] as const;
export type AgentKey = (typeof AGENT_KEYS)[number];

export interface AgentMeta {
  key: AgentKey;
  nameBn: string;
  roleBn: string;
  icon: LucideIcon;
  /** Stat keys from the agent's last run worth showing, with Bangla labels. */
  highlights: { key: string; labelBn: string }[];
  canDisable: boolean;
}

export const AGENTS: AgentMeta[] = [
  {
    key: "health",
    nameBn: "স্বাস্থ্য পরীক্ষক",
    roleBn: "প্রতি রানের শুরুতে AI, টেলিগ্রাম, চ্যানেল ও স্টোরেজ চেক করে",
    icon: HeartPulse,
    highlights: [
      { key: "ok", labelBn: "ঠিক আছে" },
      { key: "down", labelBn: "বন্ধ" },
    ],
    canDisable: false,
  },
  {
    key: "collector",
    nameBn: "সংগ্রাহক",
    roleBn: "অফিসিয়াল ওয়েবসাইট থেকে নোটিশ আনে",
    icon: Search,
    highlights: [
      { key: "new_documents", labelBn: "নতুন নোটিশ" },
      { key: "sources_failed", labelBn: "ব্যর্থ সোর্স" },
    ],
    canDisable: true,
  },
  {
    key: "analyst",
    nameBn: "বিশ্লেষক",
    roleBn: "AI দিয়ে নোটিশ পড়ে, তারিখ ও তথ্য বের করে যাচাই করে",
    icon: Brain,
    highlights: [
      { key: "analyzed", labelBn: "বিশ্লেষিত" },
      { key: "needs_review", labelBn: "রিভিউ দরকার" },
    ],
    canDisable: true,
  },
  {
    key: "editor",
    nameBn: "সম্পাদক",
    roleBn: "পোস্ট লেখে; অটো যাবে নাকি অনুমোদনে, তা ঠিক করে",
    icon: PenLine,
    highlights: [
      { key: "posts_scheduled", labelBn: "অটো পোস্ট" },
      { key: "posts_pending", labelBn: "অনুমোদনে" },
    ],
    canDisable: true,
  },
  {
    key: "reminder",
    nameBn: "রিমাইন্ডার",
    roleBn: "ডেডলাইনের রিমাইন্ডার আর রাতের ডাইজেস্ট বানায়",
    icon: AlarmClock,
    highlights: [
      { key: "reminders_created", labelBn: "রিমাইন্ডার" },
      { key: "digest_items", labelBn: "ডাইজেস্ট" },
    ],
    canDisable: true,
  },
  {
    key: "publisher",
    nameBn: "প্রকাশক",
    roleBn: "চ্যানেলে পোস্ট পাঠায়",
    icon: Megaphone,
    highlights: [
      { key: "channel_sent", labelBn: "চ্যানেলে গেছে" },
      { key: "failed", labelBn: "ব্যর্থ" },
    ],
    canDisable: true,
  },
  {
    key: "cleanup",
    nameBn: "পরিচ্ছন্নতা",
    roleBn: "দরকার নেই এমন পুরনো ফাইল মুছে স্টোরেজ খালি রাখে",
    icon: Trash2,
    highlights: [
      { key: "deleted", labelBn: "মুছেছে" },
      { key: "checked", labelBn: "চেক করেছে" },
    ],
    canDisable: true,
  },
];

export function isAgentKey(value: string): value is AgentKey {
  return (AGENT_KEYS as readonly string[]).includes(value);
}

export function agentSettingKey(key: AgentKey): string {
  return `agent:${key}:enabled`;
}

export const STATUS_LABELS: Record<AgentStatus, string> = {
  ok: "ঠিক আছে",
  degraded: "সমস্যা আছে",
  down: "বন্ধ / ব্যর্থ",
  unknown: "তথ্য নেই",
  off: "বন্ধ করা",
  quota: "কোটা শেষ — বাকিগুলো পরের রানে",
};

/** Runs must be newest first. Skipped runs are ignored when judging health. */
export function agentStatus(runs: WorkerRunRow[], enabled: boolean): { status: AgentStatus; labelBn: string } {
  const pick = (status: AgentStatus) => ({ status, labelBn: STATUS_LABELS[status] });
  if (!enabled) return pick("off");
  const judged = runs.filter((r) => r.status !== "skipped" && r.status !== "running");
  if (judged.length === 0) return pick("unknown");
  if (judged[0].status === "failed") return pick("down");
  if (judged[0].status === "partial") {
    const quotaOnly = judged[0].stats?.quota_exhausted === true && (judged[0].errors ?? []).length === 0;
    return pick(quotaOnly ? "quota" : "degraded");
  }
  if (judged.slice(0, 3).some((r) => r.status === "failed")) return pick("degraded");
  return pick("ok");
}

const MINUTE = 60_000;
export const CRON_DEGRADED_MIN = 40;
export const STALE_MIN = 70;

export function cronStatus(lastStartedAt: string | null, now: Date): HealthStatus {
  if (!lastStartedAt) return "down";
  const age = (now.getTime() - new Date(lastStartedAt).getTime()) / MINUTE;
  if (age > STALE_MIN) return "down";
  if (age >= CRON_DEGRADED_MIN) return "degraded";
  return "ok";
}

export function healthFreshness(status: HealthStatus, checkedAt: string, now: Date): HealthStatus {
  const age = (now.getTime() - new Date(checkedAt).getTime()) / MINUTE;
  return age > STALE_MIN ? "unknown" : status;
}

const SEVERITY: Record<HealthStatus, number> = { ok: 0, unknown: 1, degraded: 2, down: 3 };

export function worstStatus(statuses: HealthStatus[]): HealthStatus {
  if (statuses.length === 0) return "unknown";
  return statuses.reduce((a, b) => (SEVERITY[b] > SEVERITY[a] ? b : a));
}

export const SERVICE_LABELS: Record<string, string> = {
  gemini: "Gemini (প্রধান AI)",
  "gemini-lite": "Gemini Lite (ব্যাকআপ AI)",
  groq: "Groq (ব্যাকআপ AI)",
  telegram: "টেলিগ্রাম বট",
  channel: "চ্যানেল",
  database: "ডাটাবেস",
  storage: "ফাইল স্টোরেজ",
  cron: "স্বয়ংক্রিয় চালনা (cron)",
};

export const SERVICE_GROUPS: { titleBn: string; services: string[] }[] = [
  { titleBn: "AI", services: ["gemini", "gemini-lite", "groq"] },
  { titleBn: "টেলিগ্রাম", services: ["telegram", "channel"] },
  { titleBn: "ইনফ্রাস্ট্রাকচার", services: ["database", "storage", "cron"] },
];

/** Share of a free-plan limit from a health detail like "48 MB / 1024 MB (5%) · 77 ফাইল". */
export function usagePercent(detail: string): number | null {
  const m = /MB \/ \d+ MB \((\d+)%\)/.exec(detail);
  return m ? Math.min(Number(m[1]), 100) : null;
}
