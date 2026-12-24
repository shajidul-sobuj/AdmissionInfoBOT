import { describe, expect, it } from "vitest";
import { buildIcs } from "./ics";

const unfolded = (s: string) => s.replace(/\r\n /g, "");
const NOW = new Date("2027-01-10T05:30:00Z");

describe("buildIcs", () => {
  const ics = buildIcs(
    [
      {
        uid: "event-7@admission-info-lagbe",
        date: "2027-01-17",
        endDate: null,
        title: "খুবি, ভর্তি পরীক্ষা; ক ইউনিট",
        url: "https://ku.ac.bd/notice",
      },
      {
        uid: "event-8@admission-info-lagbe",
        date: "2027-01-31",
        endDate: "2027-02-02",
        title: "ঢাবি",
        url: null,
      },
    ],
    NOW,
  );

  it("is a VCALENDAR with the product id and CRLF line endings", () => {
    expect(ics.startsWith("BEGIN:VCALENDAR\r\n")).toBe(true);
    expect(ics.endsWith("END:VCALENDAR\r\n")).toBe(true);
    expect(ics).toContain("PRODID:-//Admission Info Lagbe//BN");
    expect(ics.replace(/\r\n/g, "")).not.toMatch(/[\r\n]/);
  });

  it("writes all-day events ending the day after", () => {
    expect(ics).toContain("DTSTART;VALUE=DATE:20270117");
    expect(ics).toContain("DTEND;VALUE=DATE:20270118");
    expect(ics).toContain("DTSTART;VALUE=DATE:20270131");
    expect(ics).toContain("DTEND;VALUE=DATE:20270203");
  });

  it("adds a one-day-before alarm, a stable uid and a DTSTAMP", () => {
    expect(ics.match(/TRIGGER:-P1D/g)).toHaveLength(2);
    expect(ics).toContain("UID:event-7@admission-info-lagbe");
    expect(ics).toContain("DTSTAMP:20270110T053000Z");
  });

  it("escapes commas, semicolons, backslashes and newlines", () => {
    expect(unfolded(ics)).toContain("SUMMARY:খুবি\\, ভর্তি পরীক্ষা\\; ক ইউনিট");
    const odd = buildIcs(
      [{ uid: "u", date: "2027-01-17", endDate: null, title: "a\\b\nc", url: null }],
      NOW,
    );
    expect(odd).toContain("SUMMARY:a\\\\b\\nc");
  });

  it("folds long lines to at most 75 octets without splitting characters", () => {
    const long = buildIcs(
      [{ uid: "u", date: "2027-01-17", endDate: null, title: "ভর্তি ".repeat(40), url: null }],
      NOW,
    );
    for (const line of long.split("\r\n")) {
      expect(new TextEncoder().encode(line).length).toBeLessThanOrEqual(75);
    }
    expect(long.replace(/\r\n /g, "")).toContain("SUMMARY:" + "ভর্তি ".repeat(40).trim());
  });
});
