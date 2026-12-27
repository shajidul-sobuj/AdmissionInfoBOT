import { existsSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { eventStatus } from "./dates";
import { localLogo, logoFor } from "./logos";
import { stageOf } from "./stage";
import type { TimelineRow } from "./timeline";

const today = "2026-12-24";
const row = (
  id: number,
  event_type: string,
  date: string,
  end_date: string | null = null,
) =>
  ({
    event: { id, event_type, date, end_date, unit_id: null, cycle_id: 1 },
    inst: { id: 1 },
    cycle: { id: 1 },
    unit: null,
    status: eventStatus(date, end_date, today),
  }) as unknown as TimelineRow;

describe("stageOf", () => {
  it("running application shows its end date", () => {
    expect(stageOf([row(1, "application_start", "2026-12-20", "2027-01-10")], today)).toEqual({
      label: "আবেদন চলছে, শেষ ১০ জানু",
      tone: "brand",
    });
  });
  it("last day of an application is danger", () => {
    expect(stageOf([row(1, "application_start", "2026-12-20", today)], today)).toEqual({
      label: "আবেদন চলছে, শেষ ২৪ ডিসে",
      tone: "danger",
    });
  });
  it("a deadline after a past start counts as running, danger when today", () => {
    const rows = [row(1, "application_start", "2026-12-01"), row(2, "application_deadline", today)];
    expect(stageOf(rows, today).tone).toBe("danger");
    expect(stageOf(rows, today).label).toBe("আবেদন চলছে, শেষ ২৪ ডিসে");
  });
  it("upcoming exam in 18 days", () => {
    expect(stageOf([row(1, "exam", "2027-01-11")], today)).toEqual({
      label: "Admission test ১৮ দিন পরে",
      tone: "brand",
    });
  });
  it("picks the nearest upcoming event and ignores past ones", () => {
    const rows = [row(1, "result", "2027-03-01"), row(2, "exam", "2027-01-11"), row(3, "exam", "2026-12-01")];
    expect(stageOf(rows, today).label).toBe("Admission test ১৮ দিন পরে");
  });
  it("event today is danger with আজ first", () => {
    expect(stageOf([row(1, "exam", today)], today)).toEqual({
      label: "আজ Admission test",
      tone: "danger",
    });
  });
  it("nothing upcoming", () => {
    expect(stageOf([], today)).toEqual({ label: "তথ্য আসছে", tone: "muted" });
    expect(stageOf([row(1, "exam", "2026-12-01")], today)).toEqual({
      label: "তথ্য আসছে",
      tone: "muted",
    });
  });
});

describe("localLogo", () => {
  it("accepts only shipped logo paths", () => {
    expect(localLogo("/logos/ku.png")).toBe("/logos/ku.png");
    expect(localLogo("https://x.test/a.png")).toBeNull();
    expect(localLogo(null)).toBeNull();
  });
});

describe("logoFor", () => {
  it("points only to files that exist", () => {
    for (const slug of ["aaub", "agri", "aiub", "aust", "bmu", "bou", "ckruet", "college", "dcu", "diu", "ewu", "gst", "iut", "jkkniu", "mist", "pust", "sau", "ulab"])
      expect(existsSync(`public${logoFor({ slug, logo_url: null })}`), slug).toBe(true);
  });
});
