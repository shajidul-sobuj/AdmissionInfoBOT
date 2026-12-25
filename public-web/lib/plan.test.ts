import { describe, expect, it } from "vitest";
import { cleanDeadline, resave, findClashes, parseFeeTaka, parseGpa, parsePlan, profileOf } from "./plan";

const DEFAULTS = {
  v: 1,
  saved: [],
  group: null,
  ssc: null,
  hsc: null,
  secondTime: false,
  units: {},
  deadlines: [],
};

describe("parsePlan", () => {
  it("returns defaults for null, garbage and non-objects", () => {
    expect(parsePlan(null)).toEqual(DEFAULTS);
    expect(parsePlan("garbage{")).toEqual(DEFAULTS);
    expect(parsePlan("42")).toEqual(DEFAULTS);
    expect(parsePlan("null")).toEqual(DEFAULTS);
    expect(parsePlan("[]")).toEqual(DEFAULTS);
  });

  it("returns defaults for a wrong version", () => {
    expect(parsePlan('{"v":2,"saved":["a"]}')).toEqual(DEFAULTS);
  });

  it("a bad field falls back alone and never drops the saved list", () => {
    const bad = {
      v: 1,
      saved: ["ku"],
      group: "arts",
      ssc: 0.5,
      hsc: "5",
      secondTime: "yes",
      units: [1],
      deadlines: "x",
    };
    expect(parsePlan(JSON.stringify(bad))).toEqual({ ...DEFAULTS, saved: ["ku"] });
  });

  it("a broken saved list does not take the GPA with it", () => {
    expect(parsePlan('{"v":1,"saved":"a","group":null,"ssc":4.5,"hsc":null}')).toEqual({ ...DEFAULTS, ssc: 4.5 });
  });

  it("loads units and deadlines, dropping broken entries", () => {
    const ok = { id: "d1", title: "ফি জমা", date: "2027-01-05", url: "https://ku.ac.bd/" };
    const raw = JSON.stringify({
      v: 1,
      saved: ["ku"],
      secondTime: true,
      units: { ku: ["A", 3], du: "B" },
      deadlines: [ok, { ...ok, id: "d2", url: "javascript:alert(1)" }, { ...ok, date: "2027-02-30" }, null],
    });
    expect(parsePlan(raw)).toMatchObject({
      secondTime: true,
      units: { ku: ["A"] },
      deadlines: [ok, { ...ok, id: "d2", url: null }],
    });
  });

  it("keeps a valid plan and drops non-string or duplicate slugs", () => {
    const raw = JSON.stringify({
      v: 1,
      saved: ["ku", 3, null, "du", "ku"],
      group: "science",
      ssc: 5,
      hsc: 4.5,
    });
    expect(parsePlan(raw)).toEqual({
      v: 1,
      saved: ["ku", "du"],
      group: "science",
      ssc: 5,
      hsc: 4.5,
      secondTime: false,
      units: {},
      deadlines: [],
    });
  });
});

it("profileOf needs group and both GPAs", () => {
  const p = { ...parsePlan(null), group: "science" as const, ssc: 5 };
  expect(profileOf(p)).toBeNull();
  expect(profileOf({ ...p, hsc: 4 })).toEqual({ group: "science", ssc: 5, hsc: 4, secondTime: false });
});

describe("cleanDeadline", () => {
  const base = { title: " ফি জমা ", date: "2027-01-05", url: "" };
  it("accepts a title and a real date; the link is optional", () => {
    expect(cleanDeadline(base)).toMatchObject({ title: "ফি জমা", date: "2027-01-05", url: null });
    expect(cleanDeadline({ ...base, url: "https://ku.ac.bd" })).toMatchObject({ url: "https://ku.ac.bd/" });
  });
  it.each([
    { title: "  " },
    { title: "ক".repeat(81) },
    { date: "" },
    { date: "2027-02-30" },
    { url: "javascript:alert(1)" },
    { url: "ku.ac.bd" },
  ])("rejects %o", (bad) => {
    expect(cleanDeadline({ ...base, ...bad })).toHaveProperty("error");
  });
});

describe("parseGpa", () => {
  it("parses Latin and Bangla digits, empty is null, out of range is undefined", () => {
    expect(parseGpa("")).toBeNull();
    expect(parseGpa(" 4.50 ")).toBe(4.5);
    expect(parseGpa("৪.৭৫")).toBe(4.75);
    expect(parseGpa("4,5")).toBe(4.5);
    for (const bad of ["5.1", "5.01", "0.99", "0", "4.5.1", "4,5,1"]) expect(parseGpa(bad)).toBeUndefined();
    expect(parseGpa("abc")).toBeUndefined();
  });
});

describe("findClashes", () => {
  it("sees an exam inside another's range, without claiming the day", () => {
    const r = { slug: "ku", date: "2027-01-10", endDate: "2027-01-13", label: "KU" };
    const out = findClashes([r, { slug: "du", date: "2027-01-12", label: "DU" }, { slug: "ru", date: "2027-01-14", label: "RU" }]);
    expect(out).toEqual([{ date: "2027-01-12", a: "KU", b: "DU", kind: "range" }]);
  });
  it("flags two institutions on the same day", () => {
    const out = findClashes([
      { slug: "ku", date: "2027-01-17", label: "খুবি" },
      { slug: "du", date: "2027-01-17", label: "ঢাবি" },
    ]);
    expect(out).toEqual([{ date: "2027-01-17", a: "খুবি", b: "ঢাবি", kind: "same_day" }]);
  });

  it("flags consecutive days, dated by the earlier exam", () => {
    const out = findClashes([
      { slug: "du", date: "2027-01-18", label: "ঢাবি" },
      { slug: "ku", date: "2027-01-17", label: "খুবি" },
    ]);
    expect(out).toEqual([{ date: "2027-01-17", a: "খুবি", b: "ঢাবি", kind: "next_day" }]);
  });

  it("works across a month boundary", () => {
    const out = findClashes([
      { slug: "ku", date: "2027-01-31", label: "খুবি" },
      { slug: "du", date: "2027-02-01", label: "ঢাবি" },
    ]);
    expect(out).toHaveLength(1);
    expect(out[0].kind).toBe("next_day");
  });

  it("ignores the same institution and dates two days apart", () => {
    expect(
      findClashes([
        { slug: "ku", date: "2027-01-17", label: "খুবি ক" },
        { slug: "ku", date: "2027-01-17", label: "খুবি খ" },
        { slug: "du", date: "2027-01-19", label: "ঢাবি" },
      ]),
    ).toEqual([]);
  });
});

describe("parseFeeTaka", () => {
  it("parses Bangla digits, commas and Latin text", () => {
    expect(parseFeeTaka("১২০০ টাকা")).toBe(1200);
    expect(parseFeeTaka("1,200 Tk")).toBe(1200);
    expect(parseFeeTaka("১,২০০ টাকা মাত্র")).toBe(1200);
  });

  it("returns null for two different amounts, no amount, or null", () => {
    expect(parseFeeTaka("ক ইউনিট ১২০০ টাকা, খ ইউনিট ১০০০ টাকা")).toBeNull();
    expect(parseFeeTaka("বিনামূল্যে")).toBeNull();
    expect(parseFeeTaka("")).toBeNull();
    expect(parseFeeTaka(null)).toBeNull();
  });

  it("counts only amounts next to a taka marker", () => {
    expect(parseFeeTaka("২০২৬ সালের বিজ্ঞপ্তিতে জানানো হবে")).toBeNull();
    expect(parseFeeTaka("১টি ইউনিট")).toBeNull();
    expect(parseFeeTaka("আবেদন ফি ১০৫০ টাকা")).toBe(1050);
    expect(parseFeeTaka("২০২৬-২৭ সেশন, ফি ১২০০ টাকা")).toBe(1200);
    expect(parseFeeTaka("৳ 1,200")).toBe(1200);
    expect(parseFeeTaka("Fee: Tk. 500")).toBe(500);
    expect(parseFeeTaka("500 TAKA")).toBe(500);
  });

  it("accepts the same amount repeated", () => {
    expect(parseFeeTaka("১২০০ টাকা (ব্যাংক চার্জসহ ১২০০ টাকা)")).toBe(1200);
  });
});

it("undoing a removal puts the university back in its place with its units", () => {
  const before = { ...DEFAULTS, v: 1 as const, saved: ["du", "ku", "ru"], units: { ku: ["A"] } };
  const after = { ...DEFAULTS, v: 1 as const, saved: ["du", "ru"] };
  expect(resave(after, "ku", before)).toEqual(before);
  expect(resave(before, "ku", before)).toEqual(before);
});
