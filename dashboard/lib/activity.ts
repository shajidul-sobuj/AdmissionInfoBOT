import { isAgentKey } from "./agents";

export const ACTIVITY_LEVELS = ["info", "warn", "error"] as const;
export type ActivityLevel = (typeof ACTIVITY_LEVELS)[number];

export function parseActivityFilters(sp: { agent?: string; level?: string; before?: string }) {
  const agent = sp.agent && (sp.agent === "admin" || isAgentKey(sp.agent)) ? sp.agent : undefined;
  const level = ACTIVITY_LEVELS.includes(sp.level as ActivityLevel) ? (sp.level as ActivityLevel) : undefined;
  const beforeDate = sp.before ? new Date(sp.before) : null;
  const before = beforeDate && !Number.isNaN(beforeDate.getTime()) ? beforeDate.toISOString() : undefined;
  return { agent, level, before };
}

export function activityHref(refType: string | null, refId: number | null, agent: string): string | null {
  if (refId === null) return null;
  switch (refType) {
    case "document":
      return `/documents/${refId}`;
    case "post":
      return "/posts";
    case "change":
      return "/changes";
    case "run":
      return isAgentKey(agent) ? `/agents/${agent}` : null;
    default:
      return null;
  }
}

const dayKey = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Dhaka" });
const dayLabel = new Intl.DateTimeFormat("bn-BD", { timeZone: "Asia/Dhaka", day: "numeric", month: "long" });

export function dayHeading(iso: string, now: Date): string {
  const d = dayKey.format(new Date(iso));
  if (d === dayKey.format(now)) return "আজ";
  if (d === dayKey.format(new Date(now.getTime() - 86_400_000))) return "গতকাল";
  return dayLabel.format(new Date(iso));
}
