import { describe, expect, it } from "vitest";
import { selectApplying, selectExams } from "./home";
import { eventStatus } from "./dates";
import type { TimelineRow } from "./timeline";

const today = "2026-12-24";
const row = (
  id: number,
  event_type: string,
  date: string,
  end_date: string | null = null,
  o: { inst?: number; cycle?: number; unit?: number | null } = {},
) =>
  ({
    event: { id, event_type, date, end_date, unit_id: o.unit ?? null, cycle_id: o.cycle ?? 1 },
    inst: { id: o.inst ?? 1 },
    cycle: { id: o.cycle ?? 1 },
    unit: null,
    status: eventStatus(date, end_date, today),
  }) as unknown as TimelineRow;
const ids = (rs: TimelineRow[]) => selectApplying(rs, today).map((r) => r.event.id);

describe("selectApplying", () => {
  it("includes a deadline after a past start", () => {
    expect(ids([row(1, "application_start", "2026-12-20"), row(2, "application_deadline", "2027-01-03")])).toEqual([2]);
  });
  it("excludes a deadline whose start is still in the future", () => {
    expect(ids([row(1, "application_start", "2026-12-28"), row(2, "application_deadline", "2027-01-10")])).toEqual([]);
  });
  it("includes a deadline with no start event", () => {
    expect(ids([row(2, "application_deadline", "2027-01-03")])).toEqual([2]);
  });
  it("excludes a deadline in the past", () => {
    expect(ids([row(2, "application_deadline", "2026-12-20")])).toEqual([]);
  });
  it("includes a range start spanning today", () => {
    expect(ids([row(1, "application_start", "2026-12-20", "2027-01-05")])).toEqual([1]);
  });
  it("a registration window counts only when it is not after a deadline", () => {
    const reg = row(1, "registration", "2026-12-20", "2027-01-05");
    expect(ids([reg])).toEqual([1]);
    expect(ids([row(2, "application_deadline", "2026-12-10"), reg])).toEqual([]);
  });
  it("includes a deadline today, once", () => {
    expect(ids([row(2, "application_deadline", today)])).toEqual([2]);
  });
  it("a unit deadline uses same-unit starts; a null-unit deadline uses any start in the cycle", () => {
    const rs = [
      row(1, "application_start", "2026-12-28", null, { unit: 5 }),
      row(2, "application_deadline", "2027-01-10", null, { unit: 5 }),
      row(3, "application_deadline", "2027-01-10", null, { unit: null }),
    ];
    expect(ids(rs)).toEqual([]);
  });
  it("excludes a null-unit deadline when the only start is a future unit start", () => {
    const rs = [
      row(1, "application_start", "2026-12-28", null, { unit: 5 }),
      row(3, "application_deadline", "2027-01-10", null, { unit: null }),
    ];
    expect(ids(rs)).toEqual([]);
  });
  it("includes a unit deadline when a null-unit start is already past", () => {
    const rs = [
      row(1, "application_start", "2026-12-20", null, { unit: null }),
      row(2, "application_deadline", "2027-01-10", null, { unit: 5 }),
    ];
    expect(ids(rs)).toEqual([2]);
  });
  it("a unit deadline prefers same-unit starts over a null-unit start", () => {
    const rs = [
      row(1, "application_start", "2026-12-20", null, { unit: null }),
      row(2, "application_start", "2026-12-28", null, { unit: 5 }),
      row(3, "application_deadline", "2027-01-10", null, { unit: 5 }),
    ];
    expect(ids(rs)).toEqual([]);
  });
});

describe("selectExams", () => {
  it("keeps only upcoming and today exams, not last_day or running", () => {
    const rs = [
      row(1, "exam", "2026-12-20", today), // last_day? ends today
      row(2, "exam", "2026-12-20"), // past start, single day
      row(3, "exam", "2026-12-22", "2027-01-02"), // running
      row(4, "exam", today),
      row(5, "exam", "2027-01-05"),
      row(6, "application_deadline", "2027-01-05"),
    ];
    const got = selectExams(rs).map((e) => e.date);
    expect(got).toEqual([today, "2027-01-05"]);
  });
});
