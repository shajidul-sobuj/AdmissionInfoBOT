import { describe, expect, it } from "vitest";
import { isUnchecked } from "./facts";

const cycle = {
  facts_url: null, application_fee_bn: null, eligibility_bn: null, exam_pattern_bn: null,
  negative_marking_bn: null, second_time_bn: null, exam_centers_bn: null,
};

describe("isUnchecked", () => {
  it("is true when a fact is shown and no official notice backs it", () => {
    expect(isUnchecked({ ...cycle, application_fee_bn: "১০০০ টাকা" })).toBe(true);
    expect(isUnchecked({ ...cycle, second_time_bn: "নেই" })).toBe(true);
  });
  it("is false once the official notice is set", () => {
    expect(isUnchecked({ ...cycle, application_fee_bn: "১০০০ টাকা", facts_url: "https://a.bd/n.pdf" })).toBe(false);
  });
  it("is false when there is no fact to doubt", () => {
    expect(isUnchecked(cycle)).toBe(false);
    expect(isUnchecked({ ...cycle, eligibility_bn: "  " })).toBe(false);
  });
});
