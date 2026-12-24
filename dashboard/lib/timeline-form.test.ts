import { describe, expect, it } from "vitest";
import {
  approvePayload,
  buildEventRow,
  buildUnitRow,
  dbErrorMessage,
  emptyEventForm,
  eventToForm,
  unitGuardMessage,
} from "./timeline-form";

const NOW = new Date("2026-12-24T10:00:00Z");
const base = {
  event_type: "exam",
  unit_id: "",
  date: "2027-01-17",
  end_date: "",
  time_text: "",
  display_bn: "",
  document_id: "",
};

describe("buildEventRow", () => {
  it("builds an all-units event with derived keys", () => {
    expect(buildEventRow(base, 7, NOW)).toEqual({
      ok: true,
      row: {
        cycle_id: 7, unit_id: null, unit_key: 0, event_type: "exam", date: "2027-01-17",
        end_date: null, time_text: null, display_bn: null, key_date: "2027-01-17",
        verification: "admin_approved", document_id: null, updated_at: NOW.toISOString(),
      },
    });
  });
  it("uses the unit id as unit_key and trims text", () => {
    const r = buildEventRow(
      { ...base, unit_id: "12", time_text: " সকাল ১০টা ", display_bn: "  ", document_id: "301" },
      7,
      NOW,
    );
    expect(r.ok && r.row).toMatchObject({
      unit_id: 12, unit_key: 12, time_text: "সকাল ১০টা", display_bn: null, document_id: 301,
    });
  });
  it("keeps a range", () => {
    const r = buildEventRow(
      { ...base, event_type: "application_start", date: "2026-12-10", end_date: "2027-01-10" },
      7,
      NOW,
    );
    expect(r.ok && r.row.end_date).toBe("2027-01-10");
  });
  it("rejects a missing date", () => {
    expect(buildEventRow({ ...base, date: "" }, 7, NOW)).toEqual({ ok: false, error: "তারিখ দিন।" });
  });
  it("rejects an end date before the date", () => {
    expect(buildEventRow({ ...base, end_date: "2027-01-16" }, 7, NOW)).toEqual({
      ok: false,
      error: "শেষ তারিখ শুরুর তারিখের আগে হতে পারে না।",
    });
  });
  it("rejects an unknown event type", () => {
    expect(buildEventRow({ ...base, event_type: "party" }, 7, NOW)).toEqual({
      ok: false,
      error: "ইভেন্টের ধরন বেছে নিন।",
    });
  });
});

describe("buildUnitRow", () => {
  it("builds a unit and rejects a blank code", () => {
    expect(buildUnitRow(" A ", " বিজ্ঞান ", 7, NOW)).toEqual({
      ok: true,
      row: { cycle_id: 7, code: "A", name_bn: "বিজ্ঞান", updated_at: NOW.toISOString() },
    });
    expect(buildUnitRow("  ", "", 7, NOW)).toEqual({ ok: false, error: "ইউনিট কোড দিন।" });
  });
});

describe("helpers", () => {
  it("approve changes only verification and updated_at", () => {
    expect(approvePayload(NOW)).toEqual({ verification: "admin_approved", updated_at: NOW.toISOString() });
  });
  it("maps duplicate errors to Bangla", () => {
    expect(dbErrorMessage({ code: "23505", message: "dup" }, "event")).toBe(
      "এই ইউনিট, ধরন ও তারিখের ইভেন্ট আগেই আছে।",
    );
    expect(dbErrorMessage({ code: "23505", message: "dup" }, "unit")).toBe("এই কোডের ইউনিট আগেই আছে।");
    expect(dbErrorMessage({ message: "boom" }, "unit")).toBe("সংরক্ষণ ব্যর্থ: boom");
  });
  it("round-trips an event row into a form", () => {
    const ev = {
      id: 1, cycle_id: 7, unit_id: 12, unit_key: 12, event_type: "exam", date: "2027-01-17",
      end_date: null, time_text: null, display_bn: "A ইউনিট", key_date: "2027-01-17",
      verification: "unverified" as const, status: null, document_id: null, created_at: "", updated_at: "",
    };
    expect(eventToForm(ev)).toEqual({ ...base, unit_id: "12", display_bn: "A ইউনিট" });
  });
  it("empty form defaults to exam", () => {
    expect(emptyEventForm()).toEqual({ ...base, date: "" });
  });
});

describe("unitGuardMessage", () => {
  it("allows changes to a unused unit", () => {
    expect(unitGuardMessage("delete", 0)).toBeNull();
    expect(unitGuardMessage("rename", 0)).toBeNull();
  });
  it("refuses deleting a unit that events use", () => {
    expect(unitGuardMessage("delete", 2)).toBe("এই ইউনিটে ২টি ইভেন্ট আছে — আগে সেগুলো সরান বা অন্য ইউনিটে নিন।");
  });
  it("refuses renaming the code of a unit that events use (the bot matches units by code)", () => {
    expect(unitGuardMessage("rename", 3)).toBe(
      "এই ইউনিটে ৩টি ইভেন্ট আছে, তাই কোড বদলানো যাবে না — বট কোড দেখে ইউনিট চেনে। শুধু বাংলা নাম বদলাতে পারেন।",
    );
  });
});
