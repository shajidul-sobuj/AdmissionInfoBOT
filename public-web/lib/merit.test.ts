import { describe, expect, it } from "vitest";
import { meritScore } from "./merit";

const base = { ssc: 5, hsc: 4.5, sscWeight: 10, hscWeight: 20, exam: 60 as number | null };

describe("meritScore", () => {
  it("adds weighted GPAs and the exam mark", () => {
    expect(meritScore(base)).toBe(200);
  });
  it("treats a null exam mark as zero", () => {
    expect(meritScore({ ...base, exam: null })).toBe(140);
  });
  it("rounds to 2 decimals", () => {
    expect(meritScore({ ssc: 4.33, hsc: 4.11, sscWeight: 1.111, hscWeight: 2.222, exam: null })).toBe(13.94);
  });
  it("throws RangeError for GPA outside 0-5", () => {
    expect(() => meritScore({ ...base, ssc: 5.5 })).toThrow(RangeError);
    expect(() => meritScore({ ...base, hsc: -1 })).toThrow(RangeError);
    expect(() => meritScore({ ...base, hsc: NaN })).toThrow(RangeError);
  });
  it("throws RangeError for negative weights", () => {
    expect(() => meritScore({ ...base, sscWeight: -1 })).toThrow(RangeError);
    expect(() => meritScore({ ...base, hscWeight: -0.1 })).toThrow(RangeError);
  });
});
