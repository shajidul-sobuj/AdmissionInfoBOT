import { describe, expect, it } from "vitest";
import { dropReasonText, reasonText } from "./format";

describe("reasons in plain words", () => {
  it("translates every code and keeps an unknown one", () => {
    expect(reasonText("scanned_pdf, evidence_missing: x")).toBe(
      "স্ক্যান করা কাগজ, তারিখ মিলিয়ে দেখুন, evidence_missing: x",
    );
  });
  it("has words for the date check", () => {
    for (const code of ["date_not_in_evidence", "evidence_not_in_document", "year_not_in_document"])
      expect(reasonText(code)).not.toBe(code);
  });
  it("says why a notice was left out", () => {
    expect(dropReasonText("menu label")).toContain("মেনু");
    expect(dropReasonText(null)).toContain("সম্পর্ক পাওয়া যায়নি");
    expect(dropReasonText("something new")).toBe("something new");
  });
});
