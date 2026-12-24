import { describe, expect, it } from "vitest";
import { activityHref, dayHeading, parseActivityFilters } from "./activity";

describe("parseActivityFilters", () => {
  it("keeps valid values", () => {
    expect(parseActivityFilters({ agent: "analyst", level: "error", before: "2026-12-24T00:00:00Z" })).toEqual({
      agent: "analyst",
      level: "error",
      before: "2026-12-24T00:00:00.000Z",
    });
  });
  it("accepts admin as agent", () => {
    expect(parseActivityFilters({ agent: "admin" }).agent).toBe("admin");
  });
  it("drops invalid values", () => {
    expect(parseActivityFilters({ agent: "hacker", level: "debug", before: "nope" })).toEqual({
      agent: undefined,
      level: undefined,
      before: undefined,
    });
  });
});

describe("activityHref", () => {
  it("links documents to their page", () => expect(activityHref("document", 5, "collector")).toBe("/documents/5"));
  it("links failed runs to the agent", () => expect(activityHref("run", 9, "publisher")).toBe("/agents/publisher"));
  it("returns null without an id", () => expect(activityHref("post", null, "editor")).toBeNull());
});

describe("dayHeading", () => {
  const now = new Date("2026-12-24T06:00:00Z"); // 12:00 in Dhaka
  it("says today", () => expect(dayHeading("2026-12-24T01:00:00Z", now)).toBe("আজ"));
  it("says yesterday", () => expect(dayHeading("2026-12-23T01:00:00Z", now)).toBe("গতকাল"));
});
