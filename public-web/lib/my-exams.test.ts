import { describe, expect, it } from "vitest";
import { isMyExam, type ExamInput } from "./my-exams";
import { DEFAULT_PLAN, type PlanState } from "./plan";

const exam = (e: Partial<ExamInput> = {}): ExamInput => ({
  slug: "ku",
  name: "খুবি",
  unitCode: "A",
  unitName: "বিজ্ঞান",
  date: "2027-01-17",
  time: null,
  ...e,
});
const plan = (p: Partial<PlanState> = {}): PlanState => ({ ...DEFAULT_PLAN, saved: ["ku"], ...p });

describe("isMyExam", () => {
  it("needs the university to be saved", () => {
    expect(isMyExam(exam(), plan({ saved: [] }), "yes")).toBe(false);
  });

  it("keeps only picked units once some are picked", () => {
    const p = plan({ units: { ku: ["C"] } });
    expect(isMyExam(exam(), p, "yes")).toBe(false);
    expect(isMyExam(exam({ unitCode: "C" }), p, "no")).toBe(true);
    expect(isMyExam(exam({ unitCode: null }), p, "unknown")).toBe(true);
  });

  it("without picks drops only units the student cannot sit", () => {
    expect(isMyExam(exam(), plan(), "no")).toBe(false);
    for (const r of ["yes", "maybe", "unknown"] as const) expect(isMyExam(exam(), plan(), r)).toBe(true);
    expect(isMyExam(exam({ unitCode: null }), plan({ units: { ku: [] } }), "yes")).toBe(true);
  });
});
