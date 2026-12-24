import { describe, expect, it } from "vitest";
import {
  STATUS_LABELS,
  bnDigits,
  daysUntil,
  dhakaDateOf,
  dhakaToday,
  eventStatus,
  formatDayBn,
} from "./dates";

describe("dhakaToday", () => {
  it("rolls to the next Dhaka day from 18:00 UTC", () => {
    expect(dhakaToday(new Date("2026-12-24T18:30:00Z"))).toBe("2026-12-25");
  });
  it("stays on the same day before 18:00 UTC", () => {
    expect(dhakaToday(new Date("2026-12-24T17:59:00Z"))).toBe("2026-12-24");
  });
});

describe("eventStatus", () => {
  it("running when today is inside the range", () => {
    expect(eventStatus("2026-12-10", "2027-01-10", "2026-12-25")).toBe("running");
  });
  it("last_day when the range ends today", () => {
    expect(eventStatus("2026-12-10", "2026-12-25", "2026-12-25")).toBe("last_day");
  });
  it("today for a single-day event today", () => {
    expect(eventStatus("2026-12-25", null, "2026-12-25")).toBe("today");
  });
  it("upcoming for a future event", () => {
    expect(eventStatus("2026-12-26", null, "2026-12-25")).toBe("upcoming");
    expect(eventStatus("2026-12-26", "2026-12-30", "2026-12-25")).toBe("upcoming");
  });
  it("past once the end (or date) has passed", () => {
    expect(eventStatus("2026-12-01", "2026-12-20", "2026-12-25")).toBe("past");
    expect(eventStatus("2026-12-01", null, "2026-12-25")).toBe("past");
  });
  it("range starting today is running", () => {
    expect(eventStatus("2026-12-25", "2026-12-30", "2026-12-25")).toBe("running");
  });
  it("has Bangla labels", () => {
    expect(STATUS_LABELS).toEqual({
      running: "চলছে",
      last_day: "শেষ দিন",
      today: "আজ",
      upcoming: "আসন্ন",
      past: "শেষ",
    });
  });
});

describe("formatting", () => {
  it("formats a day in Bangla", () => {
    expect(formatDayBn("2027-01-10")).toEqual({
      day: "১০",
      month: "জানু",
      weekday: "রবিবার",
      full: "১০ জানুয়ারি ২০২৭",
    });
  });
  it("converts digits", () => {
    expect(bnDigits(2027)).toBe("২০২৭");
    expect(bnDigits("a1-0")).toBe("a১-০");
  });
});

describe("daysUntil", () => {
  it("counts calendar days", () => {
    expect(daysUntil("2027-01-10", "2026-12-25")).toBe(16);
    expect(daysUntil("2026-12-25", "2026-12-25")).toBe(0);
    expect(daysUntil("2026-12-20", "2026-12-25")).toBe(-5);
  });
});

describe("dhakaDateOf", () => {
  it("shows the Dhaka date of a UTC timestamp", () => {
    expect(dhakaDateOf("2026-12-24T19:00:00+00:00")).toBe("2026-12-25");
    expect(dhakaDateOf("2026-12-24T17:59:00Z")).toBe("2026-12-24");
  });
  it("returns null for missing or invalid input", () => {
    expect(dhakaDateOf(null)).toBeNull();
    expect(dhakaDateOf("not a date")).toBeNull();
  });
});
