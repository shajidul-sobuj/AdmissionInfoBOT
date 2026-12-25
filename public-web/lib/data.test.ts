import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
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

// Getter-level behaviour. "use cache" is inert under vitest; stub cacheLife.
type Res = { data: unknown; error: unknown };
function chain(res: Res | (() => Res)) {
  const r = typeof res === "function" ? res : () => res;
  const q: Record<string, unknown> = {};
  for (const m of ["select", "eq", "in", "order", "limit"]) q[m] = () => q;
  q.maybeSingle = () => Promise.resolve(r());
  q.then = (f: (v: Res) => unknown, g?: (e: unknown) => unknown) =>
    Promise.resolve(r()).then(f, g);
  return q;
}

async function loadWith(getSupabase: () => unknown) {
  vi.resetModules();
  vi.doMock("next/cache", () => ({ cacheLife: () => {} }));
  vi.doMock("./supabase", () => ({ getSupabase }));
  return import("./data");
}

describe("getters", () => {
  beforeEach(() => {
    vi.spyOn(console, "error").mockImplementation(() => {});
  });
  afterEach(() => {
    vi.doUnmock("./supabase");
    vi.doUnmock("next/cache");
  });

  const boom = () => {
    throw new Error("Missing env");
  };

  it("all getters return ok:false when the client cannot be built", async () => {
    const d = await loadWith(boom);
    expect(await d.getSeason()).toEqual({ ok: false });
    expect(await d.getInstitution("x")).toEqual({ ok: false });
    expect(await d.getUpdates()).toEqual({ ok: false });
  });

  it("getInstitution: unknown slug is ok with null data and not logged", async () => {
    const d = await loadWith(() => ({
      from: () => chain({ data: null, error: null }),
    }));
    expect(await d.getInstitution("nope")).toEqual({ ok: true, data: null });
    expect(console.error).not.toHaveBeenCalled();
  });

  it("getInstitution: a query error is ok:false", async () => {
    const d = await loadWith(() => ({
      from: () => chain({ data: null, error: { message: "down" } }),
    }));
    expect(await d.getInstitution("x")).toEqual({ ok: false });
  });

  it("getInstitution: no cycles skips the cycle_id queries", async () => {
    const tables: string[] = [];
    const d = await loadWith(() => ({
      from: (t: string) => {
        tables.push(t);
        if (t === "institutions") return chain({ data: { id: 1, slug: "x" }, error: null });
        return chain({ data: [], error: null });
      },
    }));
    const r = await d.getInstitution("x");
    expect(r.ok && r.data && r.data.events).toEqual([]);
    expect(tables).not.toContain("units");
    expect(tables).not.toContain("timeline_events");
    expect(tables).not.toContain("changes");
  });
});

it("a failed read of the admin's settings runs the site as normal and says it failed", async () => {
  vi.spyOn(console, "error").mockImplementation(() => {});
  const d = await loadWith(() => ({
    rpc: async () => ({ data: null, error: { message: "no function" } }),
    from: () => chain({ data: null, error: { message: "no table" } }),
  }));
  expect(await d.readApp()).toMatchObject({ ok: false, notices: [], app: { maintenance: false, hidden: [] } });
  vi.doUnmock("./supabase");
  vi.doUnmock("next/cache");
});
