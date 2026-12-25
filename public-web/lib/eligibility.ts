import { bnDigits } from "./dates";
import { GROUPS, type Group } from "./plan";
import type { PublicCycle } from "./types";

// The rules restate each cycle's official text (see src/admission_bot/registry/eligibility.py).
// They count only while that text is unchanged, so a corrected notice switches the
// automatic answer off instead of leaving an old one on the site.

export type Result = "yes" | "maybe" | "no" | "unknown";
type Known = Exclude<Result, "unknown">;

export type Profile = { group: Group; ssc: number; hsc: number; secondTime: boolean };

export type UnitRule = {
  label: string;
  unit_codes: string[];
  groups: Group[];
  other_groups: "no" | "maybe";
  total: number | null;
  total_hi: number | null;
  each: number | null;
  ssc: number | null;
  hsc: number | null;
  condition: string | null;
};

export type Merit = { ssc: number; hsc: number; exam_max: number };
export type Rules = { units: UnitRule[]; merit: Merit | null };
export type UnitResult = { rule: UnitRule; result: Known; why: string };

export const RESULT_LABELS: Record<Result, string> = {
  yes: "Eligible",
  maybe: "Conditional",
  no: "Not eligible",
  unknown: "See notice",
};

const RANK: Record<Result, number> = { unknown: 0, no: 1, maybe: 2, yes: 3 };

const isObject = (x: unknown): x is Record<string, unknown> =>
  typeof x === "object" && x !== null && !Array.isArray(x);
const isNumber = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x);
const isStrings = (x: unknown): x is string[] =>
  Array.isArray(x) && x.every((s) => typeof s === "string");
const isGroup = (x: unknown) => GROUPS.some((g) => g.key === x);
const sameText = (a: unknown, b: string | null) =>
  typeof a === "string" && b !== null && a.normalize("NFC").trim() === b.normalize("NFC").trim();

function parseUnit(u: unknown): UnitRule | null {
  if (!isObject(u) || typeof u.label !== "string") return null;
  if (!isStrings(u.unit_codes) || !isStrings(u.groups) || !u.groups.every(isGroup)) return null;
  if (u.other_groups !== "no" && u.other_groups !== "maybe") return null;
  const minimums = [u.total, u.total_hi, u.each, u.ssc, u.hsc];
  if (!minimums.every((n) => n === null || n === undefined || isNumber(n))) return null;
  if (u.condition !== null && u.condition !== undefined && typeof u.condition !== "string") return null;
  if (isNumber(u.total_hi) && !isNumber(u.total)) return null;
  const num = (x: unknown) => (isNumber(x) ? x : null);
  return {
    label: u.label,
    unit_codes: u.unit_codes,
    groups: u.groups as Group[],
    other_groups: u.other_groups,
    total: num(u.total),
    total_hi: num(u.total_hi),
    each: num(u.each),
    ssc: num(u.ssc),
    hsc: num(u.hsc),
    condition: (u.condition as string | undefined) || null,
  };
}

/** Null when there are no rules, they are malformed, or the official text has changed since. */
export function parseRules(
  cycle: Pick<PublicCycle, "eligibility_rules" | "eligibility_bn" | "exam_pattern_bn">,
): Rules | null {
  const r = cycle.eligibility_rules;
  if (!isObject(r) || r.version !== 1 || !sameText(r.source_text, cycle.eligibility_bn)) return null;
  if (!Array.isArray(r.units) || r.units.length === 0) return null;
  const units = r.units.map(parseUnit);
  if (!units.every((u) => u !== null)) return null;
  const m = r.merit;
  const merit =
    isObject(m) &&
    isNumber(m.ssc) &&
    isNumber(m.hsc) &&
    isNumber(m.exam_max) &&
    sameText(m.source_text, cycle.exam_pattern_bn)
      ? { ssc: m.ssc, hsc: m.hsc, exam_max: m.exam_max }
      : null;
  return { units, merit };
}

const cents = (x: number) => Math.round(x * 100);
const gpa = (x: number) => bnDigits(x.toFixed(2));

/** One unit for one student. `why` is a short Bangla sentence, "" when there is nothing to add. */
export function evaluateUnit(
  rule: UnitRule,
  p: Profile,
  secondTimeText: string | null,
): { result: Known; why: string } {
  const no = (why: string) => ({ result: "no" as const, why });
  const maybe = (why: string) => ({ result: "maybe" as const, why });

  const named = rule.groups.includes(p.group);
  if (!named && rule.other_groups === "no") {
    return no(`শুধু ${rule.groups.map((g) => GROUPS.find((x) => x.key === g)!.label).join(" ও ")} বিভাগ`);
  }
  const total = cents(p.ssc) + cents(p.hsc);
  if (rule.ssc !== null && cents(p.ssc) < cents(rule.ssc)) return no(`SSC-তে অন্তত ${gpa(rule.ssc)} লাগবে`);
  if (rule.hsc !== null && cents(p.hsc) < cents(rule.hsc)) return no(`HSC-তে অন্তত ${gpa(rule.hsc)} লাগবে`);
  if (rule.each !== null && Math.min(cents(p.ssc), cents(p.hsc)) < cents(rule.each)) {
    return no(`SSC ও HSC আলাদাভাবে অন্তত ${gpa(rule.each)} লাগবে`);
  }
  if (rule.total !== null && total < cents(rule.total)) return no(`মোট অন্তত ${gpa(rule.total)} লাগবে`);

  const second = secondTimeText?.normalize("NFC").trim() ?? "";
  if (p.secondTime && second.startsWith("নেই")) return no("সেকেন্ড টাইম নেই");

  const doubts = [
    rule.condition,
    rule.total_hi !== null && total < cents(rule.total_hi)
      ? `ইউনিটভেদে মোট ${gpa(rule.total!)} থেকে ${gpa(rule.total_hi)} লাগে`
      : null,
    named ? null : "তোমার বিভাগের কথা বিজ্ঞপ্তিতে আলাদা করে লেখা নেই",
    p.secondTime && !second ? "সেকেন্ড টাইমের নিয়ম জানা যায়নি" : null,
  ].filter(Boolean);
  const why = [...doubts, p.secondTime && second ? `সেকেন্ড টাইম: ${second}` : null].filter(Boolean).join("; ");
  return doubts.length ? maybe(why) : { result: "yes", why };
}

const best = <T extends { result: Result }>(rows: T[]): T =>
  rows.reduce((a, b) => (RANK[b.result] > RANK[a.result] ? b : a));

/** The university's answer is its best unit's answer. */
export function evaluateCycle(
  rules: Rules | null,
  p: Profile,
  secondTimeText: string | null,
): { result: Result; units: UnitResult[] } {
  if (!rules) return { result: "unknown", units: [] };
  const units = rules.units.map((rule) => ({ rule, ...evaluateUnit(rule, p, secondTimeText) }));
  return { result: best(units).result, units };
}

/** The answer for one database unit; "unknown" when no rule names its code. */
export function resultForCode(
  rules: Rules | null,
  code: string,
  p: Profile,
  secondTimeText: string | null,
): Result {
  const rows = (rules?.units ?? [])
    .filter((u) => u.unit_codes.includes(code))
    .map((u) => evaluateUnit(u, p, secondTimeText));
  return rows.length ? best(rows).result : "unknown";
}

/** "বিজ্ঞান, মোট ৮.০০, আলাদা ৩.৫০" */
export function ruleText(r: UnitRule): string {
  const who =
    r.groups.length === GROUPS.length
      ? "সব বিভাগ"
      : r.groups.map((g) => GROUPS.find((x) => x.key === g)!.label).join(" ও ");
  const total =
    r.total === null ? "" : `মোট ${gpa(r.total)}${r.total_hi === null ? "" : ` থেকে ${gpa(r.total_hi)}`}`;
  return [
    who,
    total,
    r.each === null ? "" : `আলাদা ${gpa(r.each)}`,
    r.ssc === null ? "" : `SSC ${gpa(r.ssc)}`,
    r.hsc === null ? "" : `HSC ${gpa(r.hsc)}`,
  ]
    .filter(Boolean)
    .join(", ");
}

const round2 = (x: number) => Math.round((x + Number.EPSILON) * 100) / 100;

export function officialMerit(m: Merit, ssc: number, hsc: number, exam: number) {
  const points = ssc * m.ssc + hsc * m.hsc;
  const gpaMax = round2(5 * (m.ssc + m.hsc));
  return {
    gpa: round2(points),
    gpaMax,
    total: round2(points + exam),
    max: round2(gpaMax + m.exam_max),
  };
}
