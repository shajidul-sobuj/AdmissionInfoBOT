import { describe, expect, it } from "vitest";
import { icsRows } from "./calendar-file";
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

it("an event with a known start is timed in UTC and reminds a day and two hours before", () => {
  const out = buildIcs(
    [{ uid: "a", date: "2026-12-26", endDate: null, title: "x", url: null, startMs: Date.parse("2026-12-26T11:00:00+06:00") }],
    new Date("2026-12-25T00:00:00Z"),
  );
  expect(out).toContain("DTSTART:20261226T050000Z\r\n");
  expect(out).not.toContain("DTEND");
  expect(out).toContain("TRIGGER:-P1D");
  expect(out).toContain("TRIGGER:-PT2H");
});

it("an application range also gets an entry on its closing day, and shifts keep their times", () => {
  const base = { slug: "ku", when: "2027-01-05", url: null, title: "t" };
  const rows = icsRows([
    { ...base, key: "event-1", event: "KU: আবেদন শুরু", closes: "KU: আবেদনের শেষ দিন", date: "2026-12-20", endDate: "2027-01-05", time: null },
    { ...base, key: "event-2", event: "KU: পরীক্ষা", closes: null, date: "2027-01-09", endDate: null, time: "10:30 am / 03:30 pm" },
  ]);
  expect(rows.map((r) => [r.uid, r.date, r.endDate, r.title])).toEqual([
    ["event-1@admission-info-lagbe", "2026-12-20", "2027-01-05", "KU: আবেদন শুরু"],
    ["event-1-end@admission-info-lagbe", "2027-01-05", null, "KU: আবেদনের শেষ দিন"],
    ["event-2@admission-info-lagbe", "2027-01-09", null, "KU: পরীক্ষা"],
  ]);
  expect(buildIcs([rows[2]], new Date(0))).toContain("DESCRIPTION:সকাল ১০:৩০ / বিকাল ৩:৩০\r\nBEGIN:VALARM");
});
