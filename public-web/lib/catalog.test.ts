import { describe, expect, it } from "vitest";
import { buildUnis, rankResults, type Uni } from "./catalog";
import type { Rules, Profile } from "./eligibility";
import { countdownExams, examDate, examDates, latestNotices, myUnis, nearestExams, starterSteps, pickedUnits, myDates, myExams, noteFor } from "./catalog";
import { DEFAULT_PLAN } from "./plan";

const today = "2026-12-25";
const inst = (id: number, slug: string) => ({
  id, slug, name_bn: slug, name_en: null, short: null, category: "public", aliases: [], official_url: null, logo_url: null,
});
const cycle = (id: number) => ({
  id, institution_id: id, session: "2026-27", active: true, apply_url: "https://a.bd/", admit_url: null, result_url: null,
  application_fee_bn: null, eligibility_bn: null, eligibility_rules: null, exam_pattern_bn: null,
  negative_marking_bn: null, second_time_bn: "নেই", exam_centers_bn: null, verified_at: null, facts_url: null,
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
    expect(unis[0].open).toMatchObject({ end: "2027-01-05", applyUrl: "https://a.bd/" });
    expect(unis[1].open).toBeNull();
  });

  it("lists only exams still ahead, with unit and time", () => {
    expect(unis[0].exams).toMatchObject([
      { slug: "ku", unitCode: "A", unitName: "বিজ্ঞান", date: "2027-02-01", time: "11:00 am" },
    ]);
  });

  it("marks facts no official notice backs", () => {
    const one = (facts_url: string | null) =>
      buildUnis({ institutions: [inst(1, "ku")], cycles: [{ ...cycle(1), facts_url }], units: [], events: [], changes: [] }, today)[0];
    expect([one(null).unchecked, one("https://a.bd/n.pdf").unchecked, unis[1].unchecked]).toEqual([true, false, false]);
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
  secondTimeText: null, unchecked: false, unitCodes: ["A", "B", "C"], stage: { label: "", tone: "muted" }, open: null, admit: null, fee: null, exams: [], dates: [], ...over,
});
const me: Profile = { group: "science", ssc: 4, hsc: 4, secondTime: false };

describe("rankResults", () => {
  it("open applications come first by deadline, then the rest by name", () => {
    const out = rankResults(
      [
        uni("গ"),
        uni("ক"),
        uni("খ", { open: { end: "2027-01-09", applyUrl: null, ends: [] } }),
        uni("ঘ", { open: { end: "2027-01-02", applyUrl: null, ends: [] }, rules: rules({ condition: "x" }) }),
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
    id, type: "admit_card", label: "Admit card", unit: null, unitCode, date, endDate, time: null, url: null,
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
        { ...date(1, null, "2026-12-20", "2027-01-05"), type: "application_start", label: "Application start" },
        date(2, null, "2026-12-20", "2027-01-06"),
        { ...date(3, null, "2027-01-07", "2027-01-09"), type: "application_start", label: "Application start" },
      ],
    });
    const out = myDates([u], { ...DEFAULT_PLAN, saved: ["ku"] }, today);
    expect(out.map((d) => d.title)).toEqual(["ku: Application deadline", "ku: Admit card, last day", "ku: Application start"]);
    expect(out.map((d) => d.closes)).toEqual(["ku: Application deadline", null, "ku: Application deadline"]);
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

describe("nearestExams", () => {
  const row = (date: string, event_type = "exam") => ({ event: { date, event_type } });
  it("takes every exam of the next 7 days, today included", () => {
    const rows = [row("2026-12-25"), row("2026-12-26", "result"), row("2027-01-01"), row("2027-01-02")];
    expect(nearestExams(rows, today)).toEqual({ week: true, today: 1, rows: [rows[0], rows[2]] });
  });
  it("an exam that began earlier and still runs counts as today", () =>
    expect(nearestExams([row("2026-12-24")], today).today).toBe(1));
  it("a quiet week falls back to the next four", () => {
    const rows = ["03", "04", "05", "06", "07"].map((d) => row(`2027-02-${d}`));
    expect(nearestExams(rows, today)).toEqual({ week: false, today: 0, rows: rows.slice(0, 4) });
  });
});

it("the countdown's calendar entry is the same event as in the routine", () => {
  const u = uni("ku", {
    exams: [{ id: 4, slug: "ku", name: "ku", unitCode: null, unitName: "ক", date: "2027-02-01", endDate: null, time: "11:00 am", url: null }],
    dates: [{ id: 4, type: "exam", label: "Admission test", unitCode: null, unit: "ক", date: "2027-02-01", endDate: null, time: "11:00 am", url: null }],
  });
  expect(examDate([u], u.exams[0])).toEqual(myDates([u], { ...DEFAULT_PLAN, saved: ["ku"] }, today)[0]);
});

describe("examDates", () => {
  const e = (date: string, unitCode: string | null, endDate: string | null = null) => ({
    id: 1, slug: "x", name: "x", unitCode, unitName: null, date, endDate, time: null, url: null,
  });
  it("names the units of each day, a shared day once", () =>
    expect(examDates([e("2027-02-05", "C"), e("2027-02-04", "A"), e("2027-02-04", "B")])).toBe("৪ ফেব্রু (A, B), ৫ ফেব্রু (C)"));
  it("one exam for all needs no unit, a range shows both ends", () => {
    expect(examDates([e("2027-01-08", null)])).toBe("৮ জানু");
    expect(examDates([e("2027-01-10", null, "2027-01-21")])).toBe("১০ জানু থেকে ২১ জানু");
  });
  it("is empty when no exam is ahead", () => expect(examDates([])).toBe(""));
});

describe("latestNotices", () => {
  const doc = (id: number, institution_id: number, published_at: string | null, url = `https://x.bd/${id}`) =>
    ({ id, institution_id, title: ` নোটিশ ${id} `, url, published_at });
  const insts = [{ id: 1, slug: "ku" }, { id: 2, slug: "du" }];
  it("the newest notice of the last 7 days, per university", () =>
    expect(latestNotices([doc(1, 1, "2026-12-20T05:00:00Z"), doc(2, 1, "2026-12-24T05:00:00Z"), doc(3, 2, "2026-12-10T05:00:00Z")], insts, today))
      .toEqual({ ku: { title: "নোটিশ 2", href: "https://x.bd/2" } }));
  it("skips undated, future and unsafe ones", () =>
    expect(latestNotices([doc(1, 1, null), doc(2, 1, "2027-01-24T05:00:00Z"), doc(3, 1, "2026-12-24T05:00:00Z", "javascript:1")], insts, today)).toEqual({}));
});

describe("admit cards", () => {
  const season = (admitDate: string, examDay: string, until: string | null = null) => ({
    institutions: [inst(1, "ku")], cycles: [{ ...cycle(1), admit_url: "https://admit.bd/" }], units: [], changes: [],
    events: [{ ...ev(1, 1, "admit_card", admitDate), end_date: until }, ev(2, 1, "exam", examDay)],
  });
  it("are out once their day has come and the exam is still ahead", () => {
    expect(buildUnis(season("2026-12-20", "2027-01-01"), today)[0].admit).toEqual({ url: "https://admit.bd/", units: [null] });
    expect(buildUnis(season("2026-12-28", "2027-01-01"), today)[0].admit).toBeNull();
    expect(buildUnis(season("2026-12-01", "2026-12-20"), today)[0].admit).toBeNull();
  });
  it("are gone once their last day has passed", () => {
    expect(buildUnis(season("2026-12-18", "2027-01-23", today), today)[0].admit).not.toBeNull();
    expect(buildUnis(season("2026-12-10", "2027-01-23", "2026-12-20"), today)[0].admit).toBeNull();
  });
});

it("saved universities come by their first own exam, those without a date last", () => {
  const u = (slug: string, date: string | null) =>
    uni(slug, { exams: date ? [{ id: 1, slug, name: slug, unitCode: null, unitName: null, date, endDate: null, time: null, url: null }] : [] });
  const cards = myUnis([u("a", null), u("b", "2027-02-01"), u("c", "2027-01-05"), u("d", "2027-01-01")], { ...DEFAULT_PLAN, saved: ["a", "b", "c"] });
  expect(cards.map((c) => [c.uni.slug, c.exams.length])).toEqual([["c", 1], ["b", 1], ["a", 0]]);
});

it("the card's deadline and admit card are those of the picked units", () => {
  const u = uni("ku", {
    open: { end: "2026-12-26", applyUrl: null, ends: [{ end: "2026-12-26", unitCode: "A" }, { end: "2027-01-05", unitCode: "B" }] },
    admit: { url: "https://admit.bd/", units: ["A"] },
  });
  const card = (units: string[]) => myUnis([u], { ...DEFAULT_PLAN, saved: ["ku"], units: units.length ? { ku: units } : {} })[0];
  expect(card(["B"])).toMatchObject({ end: "2027-01-05", admit: null });
  expect(card(["A"])).toMatchObject({ end: "2026-12-26", admit: { url: "https://admit.bd/" } });
  expect(card([])).toMatchObject({ end: "2026-12-26", admit: { url: "https://admit.bd/" } });
});
