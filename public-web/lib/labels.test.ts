import { describe, expect, it } from "vitest";
import { filterGroups } from "./labels";
import type { MonthGroup, TimelineRow } from "./timeline";

const row = (id: number, event_type: string, category: string | null) =>
  ({ event: { id, event_type }, inst: { category } }) as unknown as TimelineRow;
const groups: MonthGroup[] = [
  { key: "2026-12", label: "ডিসেম্বর ২০২৬", rows: [row(1, "exam", "engineering"), row(2, "result", "public")] },
  { key: "2027-01", label: "জানুয়ারি ২০২৭", rows: [row(3, "registration", "public")] },
];
const ids = (gs: MonthGroup[]) => gs.flatMap((g) => g.rows.map((r) => r.event.id));

describe("filterGroups", () => {
  it("returns everything with no or unknown filters", () => {
    expect(ids(filterGroups(groups, undefined, undefined))).toEqual([1, 2, 3]);
    expect(ids(filterGroups(groups, "nope", "nope"))).toEqual([1, 2, 3]);
  });
  it("filters by event group, mapping registration to application", () => {
    expect(ids(filterGroups(groups, "application", undefined))).toEqual([3]);
    expect(ids(filterGroups(groups, "exam", undefined))).toEqual([1]);
  });
  it("combines type and category and drops empty months", () => {
    const out = filterGroups(groups, "result", "public");
    expect(ids(out)).toEqual([2]);
    expect(out).toHaveLength(1);
  });
});
