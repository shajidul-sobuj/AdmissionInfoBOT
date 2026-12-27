import { describe, expect, it } from "vitest";
import { dropReasonText, reasonText, requestedPostText, requestPostText } from "./format";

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

describe("posts the admin asked for", () => {
  const row = { status: "fetched", attempts: 0, post: null, requested_at: new Date().toISOString() };
  it("says where a request stands", () => {
    expect(requestedPostText(row)).toContain("পরের চেকে");
    expect(requestedPostText({ ...row, status: "error", attempts: 1 })).toContain("পরের চেকে");
    expect(requestedPostText({ ...row, status: "error", attempts: 3 })).toContain("বানানো যায়নি");
    expect(requestedPostText({ ...row, post: { id: 1, status: "pending_approval" } })).toContain("অনুমোদনের");
  });
  it("says when a request is taking too long", () => {
    const requested_at = new Date(Date.now() - 5 * 60 * 60 * 1000).toISOString();
    expect(requestedPostText({ ...row, status: "error", requested_at })).toContain("এখনো বানানো যায়নি");
  });
  it("answers every result of the request", () => {
    const answers = ["requested", "already", "missing", "analyzed"].map(requestPostText);
    expect(new Set(answers).size).toBe(4);
    expect(answers.every((a) => a.length <= 200)).toBe(true);
  });
});
