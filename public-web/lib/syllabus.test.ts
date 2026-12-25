import { describe, expect, it } from "vitest";
import { parseSyllabus, studyPace } from "./syllabus";

describe("parseSyllabus", () => {
  it("returns an empty list for null, bad JSON and wrong shapes", () => {
    expect(parseSyllabus(null)).toEqual([]);
    expect(parseSyllabus("{oops")).toEqual([]);
    expect(parseSyllabus("42")).toEqual([]);
    expect(parseSyllabus('{"v":2,"items":[]}')).toEqual([]);
    expect(parseSyllabus('["old","format"]')).toEqual([]);
  });
  it("keeps valid items and drops malformed ones", () => {
    const raw = JSON.stringify({
      v: 1,
      items: [
        { id: "a", text: "পদার্থবিজ্ঞান", done: true },
        { id: "b", text: "  ", done: false },
        { id: 3, text: "x", done: false },
        { id: "c", text: "গণিত", done: "yes" },
        null,
        { id: "a", text: "dup", done: false },
      ],
    });
    expect(parseSyllabus(raw)).toEqual([
      { id: "a", text: "পদার্থবিজ্ঞান", done: true },
      { id: "c", text: "গণিত", done: false },
    ]);
  });
  it("accepts an empty v1 list", () => {
    expect(parseSyllabus('{"v":1,"items":[]}')).toEqual([]);
  });
});

describe("studyPace", () => {
  it("says how many topics a day when there are more topics than days", () =>
    expect(studyPace(25, "2027-01-04", "2026-12-25")).toEqual({ days: 10, perDay: 3, every: null }));
  it("says every how many days when there is time to spare", () =>
    expect(studyPace(4, "2027-01-04", "2026-12-25")).toEqual({ days: 10, perDay: null, every: 2 }));
  it("one a day is not 'every 1 day'", () =>
    expect(studyPace(10, "2027-01-04", "2026-12-25")).toEqual({ days: 10, perDay: 1, every: null }));
  it("nothing left, or no day left, gives no pace", () => {
    expect(studyPace(0, "2027-01-04", "2026-12-25")).toBeNull();
    expect(studyPace(5, "2026-12-25", "2026-12-25")).toBeNull();
  });
});
