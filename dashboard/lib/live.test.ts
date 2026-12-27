import { describe, expect, it, vi } from "vitest";
import { editorOpen, liveAction, readPulse } from "./live";

const base = {
  now: 100_000, hidden: false, editing: false, manual: false, online: true,
  lastInput: 0, lastCheck: 95_000, lastRefresh: 90_000, dirty: false,
};

describe("liveAction", () => {
  it("waits between checks", () => expect(liveAction(base)).toBe("wait"));
  it("checks every ten seconds", () => expect(liveAction({ ...base, lastCheck: 90_000 })).toBe("check"));
  it("does nothing in a background tab", () =>
    expect(liveAction({ ...base, hidden: true, dirty: true, lastCheck: 0 })).toBe("wait"));
  it("refreshes right after a check that found something new", () =>
    expect(liveAction({ ...base, dirty: true, lastCheck: 98_000 })).toBe("refresh"));
  it("refreshes each minute even when nothing changed, so ages stay right", () =>
    expect(liveAction({ ...base, lastRefresh: 40_000, lastCheck: 98_000 })).toBe("refresh"));
  it("checks the connection first when the last check is old: a failed refresh reloads the whole page", () =>
    expect(liveAction({ ...base, dirty: true, lastCheck: 94_000 })).toBe("check"));
  it("never refreshes while offline", () => {
    expect(liveAction({ ...base, dirty: true, online: false, lastCheck: 98_000 })).toBe("wait");
    expect(liveAction({ ...base, dirty: true, online: false, lastCheck: 90_000 })).toBe("check");
  });
  it("never moves the page under an open form or a moving pointer", () => {
    expect(liveAction({ ...base, dirty: true, lastCheck: 98_000, editing: true })).toBe("wait");
    expect(liveAction({ ...base, dirty: true, lastCheck: 98_000, lastInput: 99_000 })).toBe("wait");
  });
  it("leaves lists with Approve buttons to the admin", () =>
    expect(liveAction({ ...base, dirty: true, lastCheck: 98_000, manual: true })).toBe("wait"));
});

describe("readPulse", () => {
  function client(result: { data: unknown; count: number | null; error: { message: string } | null }) {
    const q: Record<string, unknown> = { then: (ok: (v: unknown) => void) => ok(result) };
    for (const m of ["select", "eq", "order", "limit"]) q[m] = () => q;
    q.abortSignal = vi.fn(() => q);
    return { supabase: { from: () => q } as never, q };
  }
  it("changes only when an answer changes, and every read can time out", async () => {
    const a = client({ data: [{ id: 1 }], count: null, error: null });
    const first = await readPulse(a.supabase);
    expect(await readPulse(a.supabase)).toBe(first);
    expect(await readPulse(client({ data: [{ id: 2 }], count: null, error: null }).supabase)).not.toBe(first);
    expect(a.q.abortSignal).toHaveBeenCalledTimes(10);
  });
  it("throws when the database refuses", async () => {
    await expect(readPulse(client({ data: null, count: null, error: { message: "403" } }).supabase)).rejects.toThrow("403");
  });
});

describe("editorOpen", () => {
  const page = (...shown: boolean[]) =>
    ({ querySelectorAll: () => shown.map((s) => ({ getClientRects: () => (s ? [{}] : []) })) }) as unknown as ParentNode;

  it("ignores forms on visited pages that Next.js keeps hidden", () => {
    expect(editorOpen(page())).toBe(false);
    expect(editorOpen(page(false, false))).toBe(false);
    expect(editorOpen(page(false, true))).toBe(true);
  });
});
