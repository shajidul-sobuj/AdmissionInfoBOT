import { EVENT_GROUPS } from "./labels";
import type { TimelineRow } from "./timeline";

const APPLICATION_TYPES = EVENT_GROUPS[0].types as readonly string[];

/**
 * Rows for Home "আবেদন চলছে": application events running / on their last day,
 * plus application deadlines (today or later) whose application_start (same
 * institution, cycle and unit) is on or before today, or does not exist.
 * `rows` must include past rows (the start is usually in the past).
 */
export function selectApplying(rows: TimelineRow[], today: string): TimelineRow[] {
  const key = (r: TimelineRow) => `${r.inst.id}:${r.cycle.id}:${r.event.unit_id}`;
  const starts = new Map<string, string[]>();
  for (const r of rows) {
    if (r.event.event_type !== "application_start") continue;
    starts.set(key(r), [...(starts.get(key(r)) ?? []), r.event.date!]);
  }
  return rows.filter((r) => {
    if (!APPLICATION_TYPES.includes(r.event.event_type)) return false;
    if (r.status === "running" || r.status === "last_day") return true;
    if (r.event.event_type !== "application_deadline" || r.event.date! < today) return false;
    const s = starts.get(key(r));
    return !s || s.some((d) => d <= today);
  });
}
