import { describe, expect, it } from "vitest";
import { buildUnis, rankResults, type Uni } from "./catalog";
import type { Rules, Profile } from "./eligibility";
import { countdownExams, starterSteps, pickedUnits, myDates, myExams, noteFor } from "./catalog";
import { DEFAULT_PLAN } from "./plan";

const today = "2026-12-25";
const inst = (id: number, slug: string) => ({
  id, slug, name_bn: slug, name_en: null, short: null, category: "public", aliases: [], official_url: null, logo_url: null,
});
const cycle = (id: number) => ({
  id, institution_id: id, session: "2026-27", active: true, apply_url: "https://a.bd/", admit_url: null, result_url: null,
  application_fee_bn: null, eligibility_bn: null, eligibility_rules: null, exam_pattern_bn: null,
  negative_marking_bn: null, second_time_bn: "নেই", exam_centers_bn: null, verified_at: null,
});
const ev = (id: number, cycle_id: number, event_type: string, date: string, unit_id: number | null = null) => ({
  id, cycle_id, unit_id, event_type, date, end_date: null, time_text: "11:00 am", display_bn: null,
  verification: "official" as const, document: null,
});

describe("buildUnis", () => {
  const unis = buildUnis(
    {
      institutions: [inst(1, "ku"), inst(2, "du")],
      cycles: [cycle(1)],
      units: [{ id: 7, cycle_id: 1, code: "A", name_bn: "বিজ্ঞান" }],
      events: [
        ev(1, 1, "application_start", "2026-12-01"),
        ev(2, 1, "application_deadline", "2027-01-10"),
        ev(3, 1, "application_deadline", "2027-01-05"),
        ev(4, 1, "exam", "2027-02-01", 7),
        ev(5, 1, "exam", "2026-12-20", 7),
      ],
      changes: [],
    },
    today,
  );

  it("an open application carries its nearest deadline and link", () => {
    expect(unis[0].open).toEqual({ end: "2027-01-05", applyUrl: "https://a.bd/" });
    expect(unis[1].open).toBeNull();
  });

  it("lists only exams still ahead, with unit and time", () => {
    expect(unis[0].exams).toMatchObject([
      { slug: "ku", unitCode: "A", unitName: "বিজ্ঞান", date: "2027-02-01", time: "11:00 am" },
    ]);
  });

  it("an institution without a cycle is still listed", () => {
    expect(unis[1]).toMatchObject({ slug: "du", rules: null, exams: [] });
  });
});

const rules = (over: Partial<Rules["units"][number]> = {}): Rules => ({
  merit: null,
  units: [
    { label: "A", unit_codes: ["A"], groups: ["science"], other_groups: "no", total: 8, total_hi: null, each: null, ssc: null, hsc: null, condition: null, ...over },
  ],
});
const uni = (slug: string, over: Partial<Uni> = {}): Uni => ({
  slug, name: slug, short: null, nameEn: null, category: null, aliases: [], logo: null, rules: rules(),
  secondTimeText: null, unitCodes: ["A", "B", "C"], stage: { label: "", tone: "muted" }, open: null, fee: null, exams: [], dates: [], ...over,
});
const me: Profile = { group: "science", ssc: 4, hsc: 4, secondTime: false };

describe("rankResults", () => {
  it("open applications come first by deadline, then the rest by name", () => {
    const out = rankResults(
      [
        uni("গ"),
        uni("ক"),
        uni("খ", { open: { end: "2027-01-09", applyUrl: null } }),
        uni("ঘ", { open: { end: "2027-01-02", applyUrl: null }, rules: rules({ condition: "x" }) }),
        uni("no", { rules: rules({ total: 9 }) }),
        uni("none", { rules: null }),
      ],
      me,
    );
    expect(out.matches.map((m) => m.uni.slug)).toEqual(["ঘ", "খ", "ক", "গ"]);
    expect(out.no.map((m) => m.uni.slug)).toEqual(["no"]);
    expect(out.unknown.map((m) => m.uni.slug)).toEqual(["none"]);
    expect([out.yesCount, out.maybeCount]).toEqual([3, 1]);
  });

  it("is empty when no university has rules", () => {
    const out = rankResults([uni("a", { rules: null })], me);
    expect([out.matches.length, out.no.length]).toEqual([0, 0]);
  });
});

describe("myExams", () => {
  const exam = (unitCode: string | null, date: string) => ({
    id: 1, slug: "ku", name: "ku", unitCode, unitName: null, date, endDate: null, time: null, url: null,
  });
  const ku = uni("ku", { exams: [exam("B", "2027-01-02"), exam("A", "2027-01-01")] });
  const plan = { ...DEFAULT_PLAN, saved: ["ku"] };

  it("drops units the student cannot sit, sorted by date", () => {
    expect(myExams([ku], plan).map((e) => e.unitCode)).toEqual(["A", "B"]);
    const low = { ...plan, group: "science" as const, ssc: 3, hsc: 3 };
    expect(myExams([ku], low).map((e) => e.unitCode)).toEqual(["B"]);
  });
  it("ignores a picked unit that no longer exists", () => {
    const picked = (codes: string[]) => ({ ...plan, units: { ku: codes } });
    expect(myExams([ku], picked(["OLD"])).map((e) => e.unitCode)).toEqual(["A", "B"]);
    expect(myExams([ku], picked(["OLD", "B"])).map((e) => e.unitCode)).toEqual(["B"]);
    expect(pickedUnits(ku, picked(["OLD", "B"]))).toEqual(["B"]);
  });
});

describe("myDates", () => {
  const date = (id: number, unitCode: string | null, date: string, endDate: string | null = null) => ({
    id, type: "admit_card", label: "প্রবেশপত্র", unit: null, unitCode, date, endDate, time: null, url: null,
  });
  const ku = uni("ku", { dates: [date(1, "A", "2027-01-05"), date(2, "B", "2027-01-04"), date(3, null, "2026-12-01", "2027-01-03")] });

  it("merges own deadlines, drops other units and past ones, nearest first", () => {
    const plan = {
      ...DEFAULT_PLAN,
      saved: ["ku"],
      units: { ku: ["A"] },
      deadlines: [
        { id: "x", title: "টাকা জমা", date: "2027-01-04", url: null },
        { id: "y", title: "পুরোনো", date: "2026-12-24", url: null },
      ],
    };
    const out = myDates([ku], plan, today);
    expect(out.map((d) => [d.key, d.when])).toEqual([
      ["event-3", "2027-01-03"],
      ["own-x", "2027-01-04"],
      ["event-1", "2027-01-05"],
    ]);
  });
  it("a running range is named by its end, a coming one is not", () => {
    const u = uni("ku", {
      dates: [
        { ...date(1, null, "2026-12-20", "2027-01-05"), type: "application_start", label: "আবেদন শুরু" },
        date(2, null, "2026-12-20", "2027-01-06"),
        { ...date(3, null, "2027-01-07", "2027-01-09"), type: "application_start", label: "আবেদন শুরু" },
      ],
    });
    const out = myDates([u], { ...DEFAULT_PLAN, saved: ["ku"] }, today);
    expect(out.map((d) => d.title)).toEqual(["ku: আবেদনের শেষ দিন", "ku: প্রবেশপত্র, শেষ দিন", "ku: আবেদন শুরু"]);
    expect(out.map((d) => d.closes)).toEqual(["ku: আবেদনের শেষ দিন", null, "ku: আবেদনের শেষ দিন"]);
  });
  it("is empty when nothing is saved", () => expect(myDates([ku], DEFAULT_PLAN, today)).toEqual([]));
});

describe("noteFor", () => {
  const two = (a: Partial<Rules["units"][number]>, b: Partial<Rules["units"][number]>) =>
    rankResults([uni("u", { rules: { merit: null, units: [...rules(a).units, ...rules(b).units] } })], me);
  it("counts eligible units, else gives the reason", () => {
    expect(noteFor(two({}, {}).matches[0])).toBe("২টি ইউনিটে যোগ্য");
    expect(noteFor(two({ total: 9 }, { condition: "পদার্থে A লাগবে" }).matches[0])).toBe("পদার্থে A লাগবে");
    expect(noteFor(two({ total: 9 }, { total: 9 }).no[0])).toBe("মোট অন্তত ৯.০০ লাগবে");
  });
});

describe("countdownExams", () => {
  const exam = (slug: string, unitCode: string | null, date: string) => ({ id: 1, url: null, slug, name: slug, short: null, unitCode, unitName: null, date, endDate: null, time: null });
  const a = uni("a", { rules: rules({ unit_codes: ["A"] }), exams: [exam("a", "A", "2027-02-01")] });
  const b = uni("b", { rules: rules({ unit_codes: ["C"], condition: "শর্ত" }), exams: [exam("b", "C", "2027-01-01")] });
  const plan = { ...DEFAULT_PLAN, ...me };

  it("without a profile takes every exam, by date", () =>
    expect(countdownExams([a, b], DEFAULT_PLAN).map((e) => e.slug)).toEqual(["b", "a"]));
  it("with a profile keeps conditional units of the student's own group", () =>
    expect(countdownExams([a, b], plan).map((e) => e.slug)).toEqual(["b", "a"]));
  it("skips units that name another group, and units they cannot sit", () => {
    const arts = uni("arts", { rules: rules({ groups: ["humanities"], other_groups: "maybe" }), exams: [exam("arts", "A", "2027-01-01")] });
    const high = uni("high", { rules: rules({ total: 9 }), exams: [exam("high", "A", "2027-01-01")] });
    expect(countdownExams([a, arts, high], plan).map((e) => e.slug)).toEqual(["a"]);
  });
  it("keeps exams whose rules are not known", () =>
    expect(countdownExams([uni("x", { rules: null, exams: [exam("x", null, "2027-01-01")] })], plan)).toHaveLength(1));
  it("own exams come first", () =>
    expect(countdownExams([a, b], { ...plan, saved: ["b"] }).map((e) => e.slug)).toEqual(["b"]));
});

describe("starterSteps", () => {
  const p = { ...DEFAULT_PLAN, group: "science" as const, ssc: 5, hsc: 5 };
  const ku = uni("ku");
  const one = uni("one", { unitCodes: ["A"] });
  it("waits for the GPA, then follows what is saved and picked", () => {
    expect(starterSteps([ku], DEFAULT_PLAN)).toBeNull();
    expect(starterSteps([ku], p)).toEqual({ saved: false, pick: null });
    expect(starterSteps([one, ku], { ...p, saved: ["one", "ku"] })).toEqual({ saved: true, pick: "ku" });
  });
  it("is over once a unit is picked, or there is nothing to pick", () => {
    expect(starterSteps([ku], { ...p, saved: ["ku"], units: { ku: ["A"] } })).toBeNull();
    expect(starterSteps([one], { ...p, saved: ["one"] })).toBeNull();
  });
});
