import { daysUntil, bnDigits, formatDayBn } from "./dates";
import { selectApplying } from "./home";
import { eventLabel } from "./labels";
import type { TimelineRow } from "./timeline";

export type Stage = { label: string; tone: "brand" | "danger" | "muted" };

/**
 * Current stage of one institution from its timeline rows (past rows included).
 * Running application (same rule as Home) → nearest upcoming event → "তথ্য আসছে".
 */
export function stageOf(rows: TimelineRow[], today: string): Stage {
  const applying = selectApplying(rows, today);
  if (applying.length > 0) {
    const end = (r: TimelineRow) => r.event.end_date ?? r.event.date!;
    const r = applying.reduce((a, b) => (end(b) < end(a) ? b : a));
    const d = formatDayBn(end(r));
    return {
      label: `আবেদন চলছে · শেষ ${d.day} ${d.month}`,
      tone: end(r) === today ? "danger" : "brand",
    };
  }

  // Non-past rows; a running range counts as today.
  const next = rows
    .filter((r) => r.status !== "past")
    .map((r) => ({ r, date: r.event.date! < today ? today : r.event.date! }))
    .sort((a, b) => a.date.localeCompare(b.date) || a.r.event.id - b.r.event.id)[0];
  if (next) {
    const n = daysUntil(next.date, today);
    const label = eventLabel(next.r.event.event_type);
    return n === 0
      ? { label: `আজ ${label}`, tone: "danger" }
      : { label: `${label} ${bnDigits(n)} দিন পরে`, tone: "brand" };
  }
  return { label: "তথ্য আসছে", tone: "muted" };
}
