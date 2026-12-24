import { describe, expect, it } from "vitest";
import { parseSyllabus } from "./syllabus";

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
