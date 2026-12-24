import { afterEach, describe, expect, it, vi } from "vitest";
import { settle } from "./data";

afterEach(() => vi.restoreAllMocks());

describe("settle", () => {
  it("returns ok with data", async () => {
    const r = await settle(Promise.resolve({ data: [1, 2], error: null }));
    expect(r).toEqual({ ok: true, data: [1, 2] });
  });

  it("returns ok:false on an error object", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const r = await settle(Promise.resolve({ data: null, error: {} }));
    expect(r).toEqual({ ok: false });
  });

  it("returns ok:false on null data without error", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const r = await settle(Promise.resolve({ data: null, error: null }));
    expect(r).toEqual({ ok: false });
  });

  it("returns ok:false (no throw) when the promise rejects", async () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    const r = await settle(Promise.reject(new Error("network down")));
    expect(r).toEqual({ ok: false });
    expect(spy).toHaveBeenCalled();
  });
});
