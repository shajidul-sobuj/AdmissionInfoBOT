import { EVENT_GROUPS } from "./labels";
import type { TimelineRow } from "./timeline";

const APPLICATION_TYPES = EVENT_GROUPS[0].types as readonly string[];

/** Registration that starts after an application deadline of the same cycle. */
export const isEnrolment = (r: TimelineRow, rows: TimelineRow[]) =>
  r.event.event_type === "registration" &&
  rows.some(
    (d) => d.event.event_type === "application_deadline" && d.cycle.id === r.cycle.id && d.event.date! < r.event.date!,
  );

/**
 * Rows for Home "আবেদন চলছে": application events running / on their last day,
 * plus application deadlines (today or later) whose application_start (same
 * institution and cycle; for a unit deadline the same unit's starts, else
 * unit-less starts) is on or before today, or does not exist.
 * A registration window that starts after a deadline is enrolment of those selected, not an application.
 * `rows` must include past rows (the start is usually in the past).
 */
export function selectApplying(rows: TimelineRow[], today: string): TimelineRow[] {
  const starts = rows.filter((r) => r.event.event_type === "application_start");
  const startDates = (d: TimelineRow): string[] => {
    const sameCycle = starts.filter((s) => s.inst.id === d.inst.id && s.cycle.id === d.cycle.id);
    const unit = d.event.unit_id;
    if (unit === null) return sameCycle.map((s) => s.event.date!);
    const sameUnit = sameCycle.filter((s) => s.event.unit_id === unit);
    const pool = sameUnit.length > 0 ? sameUnit : sameCycle.filter((s) => s.event.unit_id === null);
    return pool.map((s) => s.event.date!);
  };
  return rows.filter((r) => {
    if (!APPLICATION_TYPES.includes(r.event.event_type)) return false;
    if (r.event.event_type === "registration" && isEnrolment(r, rows)) return false;
    if (r.status === "running" || r.status === "last_day") return true;
    if (r.event.event_type !== "application_deadline" || r.event.date! < today) return false;
    const s = startDates(r);
    return s.length === 0 || s.some((d) => d <= today);
  });
}

/** Exam candidates for the Home countdown: only exams still ahead (today or upcoming). */
export function selectExams(rows: TimelineRow[]) {
  return rows
    .filter((r) => r.event.event_type === "exam" && (r.status === "upcoming" || r.status === "today"))
    .map((r) => ({
      slug: r.inst.slug,
      name: r.inst.short ?? r.inst.name_bn,
      date: r.event.date!,
    }));
}
