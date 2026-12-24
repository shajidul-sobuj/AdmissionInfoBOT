import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it, vi } from "vitest";

const SRC = readFileSync(path.resolve(import.meta.dirname, "../public/sw.js"), "utf8");

type Handler = (e: unknown) => void;

function load(opts: { putRejects?: boolean } = {}) {
  const handlers: Record<string, Handler> = {};
  const store = new Map<string, Response>();
  const put = vi.fn(async (req: Request, res: Response) => {
    if (opts.putRejects) throw new Error("quota");
    store.set(req.url, res);
  });
  const cache = { put, match: async (req: Request) => store.get(req.url) };
  const caches = { open: async () => cache, keys: async () => [], delete: async () => true };
  const self = {
    location: { origin: "http://x.test" },
    addEventListener: (t: string, h: Handler) => (handlers[t] = h),
    skipWaiting: () => {},
    clients: { claim: async () => {} },
  };
  const fetchMock = vi.fn();
  new Function("self", "caches", "fetch", SRC)(self, caches, fetchMock);

  async function run(url: string, mode = "navigate") {
    const request = Object.assign(new Request(url), {});
    Object.defineProperty(request, "mode", { value: mode });
    let responded: Promise<Response> | undefined;
    const waits: Promise<unknown>[] = [];
    handlers.fetch({
      request,
      respondWith: (p: Promise<Response>) => (responded = p),
      waitUntil: (p: Promise<unknown>) => waits.push(p),
    });
    const res = responded ? await responded : undefined;
    await Promise.all(waits);
    return { res, put, store };
  }
  return { run, fetchMock, put, store };
}

const html = (body: string, init: ResponseInit = {}) =>
  new Response(body, { headers: { "content-type": "text/html" }, ...init });

describe("service worker caching", () => {
  it("caches an ok page without the error marker", async () => {
    const sw = load();
    sw.fetchMock.mockResolvedValue(html("<main>ok</main>"));
    const { res } = await sw.run("http://x.test/updates");
    expect(await res!.text()).toBe("<main>ok</main>");
    expect(sw.put).toHaveBeenCalledTimes(1);
  });

  it("does not cache a page containing the load-error marker", async () => {
    const sw = load();
    sw.fetchMock.mockResolvedValue(html('<div data-load-error="true">x</div>'));
    const { res } = await sw.run("http://x.test/updates");
    expect(res!.status).toBe(200);
    expect(sw.put).not.toHaveBeenCalled();
  });

  it("caches a good page whose flight payload only mentions the key", async () => {
    const sw = load();
    const body =
      '<main>ok</main><script>self.__next_f.push([1,"{\\"data-load-error\\":\\"$undefined\\"}"])</script>' +
      '<script>x={"data-load-error":"$undefined"}</script>';
    sw.fetchMock.mockResolvedValue(html(body));
    await sw.run("http://x.test/updates");
    expect(sw.put).toHaveBeenCalledTimes(1);
  });

  it("does not cache non-ok responses", async () => {
    const sw = load();
    sw.fetchMock.mockResolvedValue(html("nope", { status: 500 }));
    const { res } = await sw.run("http://x.test/updates");
    expect(res!.status).toBe(500);
    expect(sw.put).not.toHaveBeenCalled();
  });

  it("returns the network response even when cache.put rejects", async () => {
    const sw = load({ putRejects: true });
    sw.fetchMock.mockResolvedValue(html("<main>fresh</main>"));
    const { res } = await sw.run("http://x.test/updates");
    expect(await res!.text()).toBe("<main>fresh</main>");
    expect(sw.put).toHaveBeenCalled();
  });

  it("falls back to the cached copy when offline", async () => {
    const sw = load();
    sw.fetchMock.mockResolvedValueOnce(html("<main>cached</main>"));
    await sw.run("http://x.test/updates");
    sw.fetchMock.mockRejectedValueOnce(new TypeError("offline"));
    const { res } = await sw.run("http://x.test/updates");
    expect(await res!.text()).toBe("<main>cached</main>");
  });

  it("an outage page does not overwrite the last good copy", async () => {
    const sw = load();
    sw.fetchMock.mockResolvedValueOnce(html("<main>good</main>"));
    await sw.run("http://x.test/updates");
    sw.fetchMock.mockResolvedValueOnce(html('<div data-load-error="true">err</div>'));
    await sw.run("http://x.test/updates");
    sw.fetchMock.mockRejectedValueOnce(new TypeError("offline"));
    const { res } = await sw.run("http://x.test/updates");
    expect(await res!.text()).toBe("<main>good</main>");
  });

  it("ignores cross-origin requests", async () => {
    const sw = load();
    const { res } = await sw.run("http://other.test/a");
    expect(res).toBeUndefined();
    expect(sw.fetchMock).not.toHaveBeenCalled();
  });
});
