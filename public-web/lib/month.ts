import type { TimelineRow } from "./timeline";

const DAY = 86_400_000;

export function parseMonth(v: string | undefined, today: string): string {
  return v && /^20\d{2}-(0[1-9]|1[0-2])$/.test(v) ? v : today.slice(0, 7);
}

export function shiftMonth(ym: string, by: number): string {
  const [y, m] = ym.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1 + by, 1)).toISOString().slice(0, 7);
}

/** The month in whole weeks, Saturday first. */
export function monthGrid(ym: string): { iso: string; inMonth: boolean }[] {
  const [y, m] = ym.split("-").map(Number);
  const first = Date.UTC(y, m - 1, 1);
  const lead = (new Date(first).getUTCDay() + 1) % 7;
  const days = new Date(Date.UTC(y, m, 0)).getUTCDate();
  return Array.from({ length: Math.ceil((lead + days) / 7) * 7 }, (_, i) => {
    const iso = new Date(first + (i - lead) * DAY).toISOString().slice(0, 10);
    return { iso, inMonth: iso.startsWith(ym) };
  });
}

/** Rows per day; a range counts on its first and its last day. */
export function rowsByDay(rows: TimelineRow[]): Map<string, TimelineRow[]> {
  const out = new Map<string, TimelineRow[]>();
  for (const r of rows) {
    for (const d of new Set([r.event.date!, r.event.end_date ?? r.event.date!])) {
      out.set(d, [...(out.get(d) ?? []), r]);
    }
  }
  return out;
}

/** Rows whose days touch the span from `from` to `to`. */
export const rowsWithin = (rows: TimelineRow[], from: string, to: string) =>
  rows.filter((r) => r.event.date! <= to && (r.event.end_date ?? r.event.date!) >= from);
