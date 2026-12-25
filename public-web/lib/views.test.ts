import { describe, expect, it } from "vitest";
import { cleanPage, cleanQuery } from "./circulars";
import { compareRows } from "./compare";
import type { InstitutionDetail } from "./data";
import { monthGrid, parseMonth, rowsByDay, rowsWithin, shiftMonth } from "./month";
import { matchUni } from "./search";
import { isNew } from "./seen";
import { shareLines } from "./share-card";
import { buildSteps } from "./steps";
import type { TimelineRow } from "./timeline";
import type { PublicCycle } from "./types";
import { eventStatus } from "./dates";

const today = "2026-12-25";
const row = (id: number, event_type: string, date: string, end_date: string | null = null) =>
  ({
    event: { id, event_type, date, end_date, unit_id: null, time_text: null },
    inst: { id: 1 },
    cycle: { id: 1 },
    unit: null,
    status: eventStatus(date, end_date, today),
    source: null,
  }) as unknown as TimelineRow;
const cycle = { apply_url: "https://a.bd/", admit_url: "javascript:alert(1)", result_url: null } as PublicCycle;

describe("matchUni", () => {
  const ku = { name: "খুলনা বিশ্ববিদ্যালয়", nameEn: "Khulna University", short: "খুবি", aliases: ["KU"] };
  it.each(["k u", "KU", "খুবি", "khulna", " K.U ", "বিশ্ববিদ্যাল\u09df", "বিশ্ববিদ্যাল\u09af\u09bc", ""])("finds %j", (q) => {
    expect(matchUni(q, ku)).toBe(true);
  });
  it("rejects other text", () => expect(matchUni("zzz", ku)).toBe(false));
});

describe("buildSteps", () => {
  it("always gives five steps; a missing date says so", () => {
    const s = buildSteps([], cycle, today);
    expect(s.map((x) => x.key)).toEqual(["start", "deadline", "admit", "exam", "result"]);
    expect(s.every((x) => x.state === "missing")).toBe(true);
  });
  it("marks past, current and coming steps", () => {
    const s = buildSteps(
      [
        row(1, "application_start", "2026-12-01"),
        row(2, "application_deadline", "2027-01-05"),
        row(3, "exam", "2027-02-02"),
        row(4, "exam", "2027-02-01"),
      ],
      cycle,
      today,
    );
    expect(s.map((x) => x.state)).toEqual(["done", "now", "missing", "next", "missing"]);
    expect(s[3].dates.map((d) => d.date)).toEqual(["2027-02-01", "2027-02-02"]);
  });
  it("reads an application given as one range", () => {
    const s = buildSteps([row(1, "application_start", "2026-12-01", "2027-01-05")], cycle, today);
    expect([s[0].state, s[1].state, s[1].dates]).toEqual(["done", "now", [{ date: "2027-01-05", end: null }]]);
  });
  it("a range is current until its last day", () => {
    const s = buildSteps([row(1, "admit_card", "2026-12-18", "2026-12-25"), row(2, "exam", "2026-12-10", "2026-12-24")], cycle, today);
    expect([s[2].state, s[3].state]).toEqual(["now", "done"]);
    expect(s[2].dates).toEqual([{ date: "2026-12-18", end: "2026-12-25" }]);
  });
  it("enrolment after the deadline is not an open application", () => {
    const s = buildSteps([row(1, "application_deadline", "2026-12-10"), row(2, "registration", "2026-12-20", "2027-01-17")], cycle, today);
    expect([s[0].state, s[1].state]).toEqual(["missing", "done"]);
  });
  it("links only to safe addresses", () => {
    const rows = [row(1, "application_deadline", "2027-01-05"), row(2, "admit_card", "2026-12-20")];
    const s = buildSteps(rows, cycle, today);
    expect([s[1].link, s[2].link]).toEqual(["https://a.bd/", null]);
  });
  it("offers no link before a step opens, or to apply once that is over", () => {
    const c = { ...cycle, admit_url: "https://a.bd/admit", result_url: "https://a.bd/result" };
    const links = (rows: ReturnType<typeof row>[]) => buildSteps(rows, c, today).map((x) => x.link);
    expect(links([row(1, "admit_card", "2027-01-20")])).toEqual([null, null, null, null, null]);
    expect(links([row(1, "application_deadline", "2026-12-01"), row(2, "admit_card", "2026-12-20"), row(3, "result", today)])).toEqual([
      null, null, "https://a.bd/admit", null, "https://a.bd/result",
    ]);
  });
});

describe("month", () => {
  it("finds rows that cover a day or a month", () => {
    const rs = [row(1, "application_start", "2026-11-20", "2027-01-05"), row(2, "exam", "2027-01-09")];
    const ids = (a: string, b: string) => rowsWithin(rs, a, b).map((r) => r.event.id);
    expect([ids("2026-12-01", "2026-12-31"), ids("2027-01-05", "2027-01-05"), ids("2027-01-06", "2027-01-08")]).toEqual([[1], [1], []]);
  });
  it("weeks start on Saturday and are whole", () => {
    const g = monthGrid("2027-01");
    expect(g[0]).toEqual({ iso: "2026-12-26", inMonth: false });
    expect(g.length % 7).toBe(0);
    expect(g.filter((d) => d.inMonth)).toHaveLength(31);
    expect(monthGrid("2027-02").filter((d) => d.inMonth)).toHaveLength(28);
  });
  it("falls back to this month for a bad value and crosses years", () => {
    for (const bad of [undefined, "x", "2027-13", "2027-1"]) expect(parseMonth(bad, today)).toBe("2026-12");
    expect(parseMonth("2027-03", today)).toBe("2027-03");
    expect([shiftMonth("2026-12", 1), shiftMonth("2027-01", -1)]).toEqual(["2027-01", "2026-12"]);
  });
  it("a range counts on its first and last day", () => {
    const m = rowsByDay([row(1, "application_start", "2027-01-01", "2027-01-09"), row(2, "exam", "2027-01-09")]);
    expect([m.get("2027-01-01")?.length, m.get("2027-01-05"), m.get("2027-01-09")?.length]).toEqual([1, undefined, 2]);
  });
});

it("compare says when a fact is missing", () => {
  const d = (fee: string | null) =>
    ({
      inst: { id: 1, name_bn: "ক" },
      cycles: [{ id: 1, institution_id: 1, active: true, session: "2026-27", application_fee_bn: fee }],
      units: [], events: [], changes: [], documents: [],
    }) as unknown as InstitutionDetail;
  const rows = compareRows(d("৫০০ টাকা"), d(null), today);
  expect(rows.find((r) => r.label === "Application fee")).toEqual({ label: "Application fee", a: "৫০০ টাকা", b: "এখনো আসেনি" });
});

it("compare shows a passed deadline and the end of an application range", () => {
  const d = (events: [string, string, string | null][]) =>
    ({
      inst: { id: 1, name_bn: "ক" },
      cycles: [{ id: 1, institution_id: 1, active: true, session: "2026-27" }],
      units: [], changes: [], documents: [],
      events: events.map(([event_type, date, end_date], id) => ({ id, cycle_id: 1, unit_id: null, event_type, date, end_date, time_text: null, document: null })),
    }) as unknown as InstitutionDetail;
  const rows = compareRows(
    d([["application_deadline", "2026-12-10", null], ["exam", "2026-12-20", null]]),
    d([["application_start", "2026-12-20", "2027-01-05"], ["exam", "2027-01-10", "2027-01-13"]]),
    today,
  );
  expect(rows.find((r) => r.label === "Application deadline")).toMatchObject({ a: "১০ ডিসেম্বর ২০২৬ (শেষ হয়ে গেছে)", b: "৫ জানুয়ারি ২০২৭" });
  expect(rows.find((r) => r.label === "Exam")).toMatchObject({
    a: "২০ ডিসেম্বর ২০২৬ (শেষ হয়ে গেছে)", b: "১০ জানুয়ারি ২০২৭ থেকে ১৩ জানুয়ারি ২০২৭",
  });
});

describe("circulars input", () => {
  it("escapes wildcards and limits length", () => {
    expect(cleanQuery("  50%_a\\ ")).toBe("50\\%\\_a\\\\");
    expect(cleanQuery("a*b")).toBe("a_b");
    expect(cleanQuery("বিশ্ববিদ্যাল\u09df")).toBe(cleanQuery("বিশ্ববিদ্যাল\u09af\u09bc"));
    expect(cleanQuery("a".repeat(99))).toHaveLength(60);
  });
  it("bad pages become 1", () => {
    for (const p of [undefined, "0", "-1", "abc", "1.5"]) expect(cleanPage(p)).toBe(1);
    expect(cleanPage("3")).toBe(3);
  });
});

it("share card lists ten exams, then how many are left", () => {
  const exams = Array.from({ length: 12 }, (_, i) => ({
    slug: "ku", name: "খুবি", unitCode: "A", unitName: "বিজ্ঞান", date: `2027-01-${String(i + 1).padStart(2, "0")}`, time: "11:00 am",
  }));
  const out = shareLines(exams);
  expect(out.lines).toHaveLength(10);
  expect(out.lines[0]).toEqual({ date: "2027-01-01", title: "খুবি, বিজ্ঞান", time: "সকাল ১১:০০" });
  expect(out.more).toBe("আরও ২টি");
  expect(shareLines(exams.slice(0, 2)).more).toBeNull();
});

it("isNew: nothing on the first visit, undated never", () => {
  expect(isNew("2026-12-25T10:00:00Z", null)).toBe(false);
  expect(isNew(null, "2026-12-01T00:00:00Z")).toBe(false);
  expect(isNew("2026-12-25T10:00:00+00:00", "2026-12-24T00:00:00.000Z")).toBe(true);
  expect(isNew("2026-12-23T10:00:00+00:00", "2026-12-24T00:00:00.000Z")).toBe(false);
});
