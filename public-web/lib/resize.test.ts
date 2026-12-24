import { describe, expect, it } from "vitest";
import { coverRect } from "./resize";

describe("coverRect", () => {
  it("crops width of a landscape source to a square", () => {
    expect(coverRect(400, 200, 300, 300)).toEqual({ sx: 100, sy: 0, sw: 200, sh: 200 });
  });
  it("crops height of a portrait source to a wide target", () => {
    expect(coverRect(300, 300, 300, 100)).toEqual({ sx: 0, sy: 100, sw: 300, sh: 100 });
  });
  it("keeps the whole source when the ratio already matches", () => {
    expect(coverRect(600, 160, 300, 80)).toEqual({ sx: 0, sy: 0, sw: 600, sh: 160 });
  });
});
