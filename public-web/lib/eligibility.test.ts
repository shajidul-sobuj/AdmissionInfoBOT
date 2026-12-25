import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import {
  evaluateCycle,
  evaluateUnit,
  officialMerit,
  parseRules,
  resultForCode,
  type Profile,
  type UnitRule,
} from "./eligibility";

const rule = (r: Partial<UnitRule> = {}): UnitRule => ({
  label: "বিজ্ঞান (A)",
  unit_codes: ["A"],
  groups: ["science"],
  other_groups: "no",
  total: null,
  total_hi: null,
  each: null,
  ssc: null,
  hsc: null,
  condition: null,
  ...r,
});
const me = (p: Partial<Profile> = {}): Profile => ({
  group: "science",
  ssc: 5,
  hsc: 5,
  secondTime: false,
  ...p,
});
const cycle = (units: unknown[], extra: Record<string, unknown> = {}) => ({
  eligibility_bn: "নিয়ম",
  exam_pattern_bn: "MCQ ১০০",
  eligibility_rules: { version: 1, source_text: "নিয়ম", units, merit: null, ...extra },
});

describe("evaluateUnit", () => {
  it("handles a group the rule does not name", () => {
    expect(evaluateUnit(rule(), me({ group: "business" }), null).result).toBe("no");
    expect(evaluateUnit(rule({ other_groups: "maybe" }), me({ group: "business" }), null).result).toBe("maybe");
  });

  it.each([
    [{ total: 8 }, { ssc: 4, hsc: 3.99 }],
    [{ each: 3.5 }, { ssc: 3.49, hsc: 5 }],
    [{ ssc: 4 }, { ssc: 3.99 }],
    [{ hsc: 5 }, { hsc: 4.99 }],
  ])("a missed minimum is no: %o", (r, p) => {
    const out = evaluateUnit(rule(r), me(p), null);
    expect(out.result).toBe("no");
    expect(out.why).not.toBe("");
  });

  it("a missed minimum is still no for a group that may apply", () => {
    const r = rule({ other_groups: "maybe", total: 7 });
    expect(evaluateUnit(r, me({ group: "business", ssc: 3, hsc: 3 }), null).result).toBe("no");
  });

  it("a total range is maybe inside and yes from its top", () => {
    const r = rule({ total: 7.5, total_hi: 8 });
    expect(evaluateUnit(r, me({ ssc: 3.75, hsc: 3.75 }), null).result).toBe("maybe");
    expect(evaluateUnit(r, me({ ssc: 4, hsc: 4 }), null).result).toBe("yes");
  });

  it("adds GPAs without floating point loss", () => {
    for (const [ssc, hsc] of [[4.1, 3.9], [4.35, 3.65], [4.57, 3.43]]) {
      expect(evaluateUnit(rule({ total: 8 }), me({ ssc, hsc }), null).result).toBe("yes");
    }
  });

  it("a condition caps at maybe", () => {
    const r = rule({ total: 8, condition: "জীববিজ্ঞান থাকতে হবে" });
    expect(evaluateUnit(r, me(), null)).toEqual({ result: "maybe", why: "জীববিজ্ঞান থাকতে হবে" });
    expect(evaluateUnit(r, me({ ssc: 3, hsc: 3 }), null).result).toBe("no");
  });

  it("keeps every doubt, not only the first", () => {
    const r = rule({ other_groups: "maybe", condition: "বাছাই হয়" });
    expect(evaluateUnit(r, me({ group: "business", secondTime: true }), "আছে")).toEqual({
      result: "maybe",
      why: "বাছাই হয়; তোমার বিভাগের কথা বিজ্ঞপ্তিতে আলাদা করে লেখা নেই; সেকেন্ড টাইম: আছে",
    });
  });

  it("a range without its lower end is rejected instead of crashing", () => {
    expect(parseRules(cycle([rule({ total_hi: 8 })]))).toBeNull();
  });

  it("applies the second-time text only to second timers", () => {
    expect(evaluateUnit(rule(), me(), "নেই").result).toBe("yes");
    expect(evaluateUnit(rule(), me({ secondTime: true }), "নেই (শুধু HSC ২০২৬)").result).toBe("no");
    expect(evaluateUnit(rule(), me({ secondTime: true }), "আছে (৩ নম্বর কর্তন)")).toEqual({
      result: "yes",
      why: "সেকেন্ড টাইম: আছে (৩ নম্বর কর্তন)",
    });
    expect(evaluateUnit(rule(), me({ secondTime: true }), null).result).toBe("maybe");
  });
});

describe("evaluateCycle and resultForCode", () => {
  const rules = parseRules(
    cycle([rule({ total: 9 }), rule({ label: "B", unit_codes: ["B", "B1"], total: 7 })]),
  )!;

  it("the best unit wins", () => {
    expect(evaluateCycle(rules, me({ ssc: 4, hsc: 4 }), null).result).toBe("yes");
    expect(evaluateCycle(rules, me({ ssc: 2, hsc: 2 }), null).result).toBe("no");
    expect(evaluateCycle(null, me(), null)).toEqual({ result: "unknown", units: [] });
  });

  it("looks a unit up by any of its codes", () => {
    expect(resultForCode(rules, "B1", me({ ssc: 4, hsc: 4 }), null)).toBe("yes");
    expect(resultForCode(rules, "A", me({ ssc: 4, hsc: 4 }), null)).toBe("no");
    expect(resultForCode(rules, "IBA", me(), null)).toBe("unknown");
    expect(resultForCode(null, "A", me(), null)).toBe("unknown");
  });
});

describe("parseRules", () => {
  it.each([
    ["another version", { version: 2 }],
    ["changed official text", { source_text: "পুরনো নিয়ম" }],
    ["units that are not a list", { units: "x" }],
    ["no units", { units: [] }],
    ["an unknown group", { units: [{ ...rule(), groups: ["arts"] }] }],
    ["a text minimum", { units: [{ ...rule(), total: "8" }] }],
    ["a missing other_groups", { units: [{ ...rule(), other_groups: undefined }] }],
  ])("rejects %s", (_name, extra) => {
    expect(parseRules(cycle([rule()], extra))).toBeNull();
  });

  it("rejects empty rules and a missing official text", () => {
    expect(parseRules({ ...cycle([rule()]), eligibility_rules: null })).toBeNull();
    expect(parseRules({ ...cycle([rule()]), eligibility_bn: null })).toBeNull();
  });

  it("treats both encodings of য় as the same text", () => {
    const c = cycle([rule()], { source_text: "\u09af\u09bc" });
    expect(parseRules({ ...c, eligibility_bn: " \u09df " })).not.toBeNull();
  });

  it("drops only merit when the exam pattern changed or merit is malformed", () => {
    const merit = { ssc: 8, hsc: 12, exam_max: 100, source_text: "MCQ ১০০" };
    expect(parseRules(cycle([rule()], { merit }))?.merit).toEqual({ ssc: 8, hsc: 12, exam_max: 100 });
    const changed = { ...cycle([rule()], { merit }), exam_pattern_bn: "MCQ ৮০" };
    expect(parseRules(changed)).toMatchObject({ merit: null, units: [{ label: "বিজ্ঞান (A)" }] });
    expect(parseRules(cycle([rule()], { merit: { ssc: "8" } }))?.merit).toBeNull();
  });

  it("accepts every rule the bot ships", () => {
    const file = path.resolve(
      import.meta.dirname,
      "../../src/admission_bot/registry/eligibility_2026_27.json",
    );
    const all = JSON.parse(readFileSync(file, "utf8")) as Record<
      string,
      { source_text: string; merit: { source_text: string } | null }
    >;
    for (const [slug, r] of Object.entries(all)) {
      const parsed = parseRules({
        eligibility_rules: r,
        eligibility_bn: r.source_text,
        exam_pattern_bn: r.merit?.source_text ?? null,
      });
      expect(parsed, slug).not.toBeNull();
      expect(parsed!.merit !== null, slug).toBe(r.merit !== null);
    }
  });
});

it("computes the official merit score", () => {
  expect(officialMerit({ ssc: 8, hsc: 12, exam_max: 100 }, 5, 5, 70)).toEqual({
    gpa: 100,
    gpaMax: 100,
    total: 170,
    max: 200,
  });
  expect(officialMerit({ ssc: 1.5, hsc: 2.5, exam_max: 80 }, 4.83, 4.67, 60.25).total).toBe(79.17);
});
