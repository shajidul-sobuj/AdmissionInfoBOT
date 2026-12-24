import { MONTHS_FULL, bnDigits, eventStatus, type EventStatus } from "./dates";
import type {
  PublicChange,
  PublicCycle,
  PublicEvent,
  PublicInstitution,
  PublicUnit,
} from "./types";

export type SourceLink =
  | { href: string; label: string }
  | { href: null; label: "সূত্র: অ্যাডমিন যাচাই করেছেন" };

export type TimelineRow = {
  event: PublicEvent;
  inst: PublicInstitution;
  cycle: PublicCycle;
  unit: PublicUnit | null;
  status: EventStatus;
  source: SourceLink | null;
  previousDate: { field: "date" | "end_date"; iso: string | null; text: string } | null;
};

export type MonthGroup = { key: string; label: string; rows: TimelineRow[] };

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

/** Only http(s) URLs count as links (same rule as the dashboard). */
export function safeExternalUrl(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    const parsed = new URL(url.trim());
    return parsed.protocol === "http:" || parsed.protocol === "https:"
      ? parsed.toString()
      : null;
  } catch {
    return null;
  }
}

const CYCLE_STEP: Record<string, ["apply_url" | "admit_url" | "result_url", string]> = {
  application_start: ["apply_url", "আবেদনের লিংক"],
  application_deadline: ["apply_url", "আবেদনের লিংক"],
  registration: ["apply_url", "আবেদনের লিংক"],
  admit_card: ["admit_url", "প্রবেশপত্রের লিংক"],
  seat_plan: ["admit_url", "প্রবেশপত্রের লিংক"],
  result: ["result_url", "ফলাফলের লিংক"],
  merit_list: ["result_url", "ফলাফলের লিংক"],
  waiting_list: ["result_url", "ফলাফলের লিংক"],
};

export function sourceFor(
  ev: PublicEvent,
  cycle: PublicCycle,
  inst: PublicInstitution,
): SourceLink | null {
  const doc = safeExternalUrl(ev.document?.url);
  if (doc) return { href: doc, label: "অফিসিয়াল নোটিশ" };

  const step = CYCLE_STEP[ev.event_type];
  if (step) {
    const href = safeExternalUrl(cycle[step[0]]);
    if (href) return { href, label: step[1] };
  }

  const site = safeExternalUrl(inst.official_url);
  if (site) return { href: site, label: "অফিসিয়াল সাইট" };

  if (ev.verification === "admin_approved") {
    return { href: null, label: "সূত্র: অ্যাডমিন যাচাই করেছেন" };
  }
  return null;
}

/** Newest applied date/end_date change per event id. */
function previousDates(changes: PublicChange[]) {
  const newest = new Map<number, PublicChange>();
  for (const c of changes) {
    if (c.entity !== "timeline_event") continue;
    if (c.field !== "date" && c.field !== "end_date") continue;
    if (c.old_value === null) continue;
    const cur = newest.get(c.entity_id);
    if (
      !cur ||
      c.created_at > cur.created_at ||
      (c.created_at === cur.created_at && c.id > cur.id)
    ) {
      newest.set(c.entity_id, c);
    }
  }
  return newest;
}

function monthGroups(rows: TimelineRow[]): MonthGroup[] {
  const groups: MonthGroup[] = [];
  for (const row of rows) {
    const key = row.event.date!.slice(0, 7);
    let g = groups[groups.length - 1];
    if (!g || g.key !== key) {
      const [y, m] = key.split("-").map(Number);
      g = { key, label: `${MONTHS_FULL[m - 1]} ${bnDigits(y)}`, rows: [] };
      groups.push(g);
    }
    g.rows.push(row);
  }
  return groups;
}

/** Newest active cycle (greatest session string) per institution id. */
export function newestActiveCycles(cycles: PublicCycle[]): Map<number, PublicCycle> {
  const newest = new Map<number, PublicCycle>();
  for (const c of cycles) {
    if (!c.active) continue;
    const cur = newest.get(c.institution_id);
    if (!cur || c.session > cur.session) newest.set(c.institution_id, c);
  }
  return newest;
}

export function buildTimeline(
  input: {
    institutions: PublicInstitution[];
    cycles: PublicCycle[];
    units: PublicUnit[];
    events: PublicEvent[];
    changes: PublicChange[];
  },
  today: string,
): { past: MonthGroup[]; upcoming: MonthGroup[] } {
  const instById = new Map(input.institutions.map((i) => [i.id, i]));
  const unitById = new Map(input.units.map((u) => [u.id, u]));

  const cycleById = new Map<number, PublicCycle>();
  for (const c of newestActiveCycles(input.cycles).values()) cycleById.set(c.id, c);

  const prev = previousDates(input.changes);
  const rows: TimelineRow[] = [];
  for (const event of input.events) {
    if (!event.date || !ISO_DATE.test(event.date)) continue;
    const cycle = cycleById.get(event.cycle_id);
    const inst = cycle && instById.get(cycle.institution_id);
    if (!cycle || !inst) continue;

    const endDate =
      event.end_date && ISO_DATE.test(event.end_date) ? event.end_date : null;
    const change = prev.get(event.id);
    rows.push({
      event,
      inst,
      cycle,
      unit: event.unit_id === null ? null : (unitById.get(event.unit_id) ?? null),
      status: eventStatus(event.date, endDate, today),
      source: sourceFor(event, cycle, inst),
      previousDate: change
        ? {
            field: change.field as "date" | "end_date",
            iso: ISO_DATE.test(change.old_value!) ? change.old_value : null,
            text: change.old_value!,
          }
        : null,
    });
  }

  rows.sort(
    (a, b) =>
      a.event.date!.localeCompare(b.event.date!) ||
      a.inst.name_bn.localeCompare(b.inst.name_bn, "bn") ||
      a.event.id - b.event.id,
  );

  return {
    past: monthGroups(rows.filter((r) => r.status === "past")),
    upcoming: monthGroups(rows.filter((r) => r.status !== "past")),
  };
}
