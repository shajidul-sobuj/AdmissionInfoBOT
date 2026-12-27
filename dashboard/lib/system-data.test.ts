import { afterEach, describe, expect, it, vi } from "vitest";
import { checkPublicSite } from "./system-data";

afterEach(() => vi.unstubAllGlobals());
const answer = (body: string, status = 200) => vi.stubGlobal("fetch", vi.fn(async () => new Response(body, { status })));
const at = (n: number) => new Date(n * 1_000_000); // far apart, so no answer is reused

describe("checkPublicSite", () => {
  it("tells a working site from one without data and one that is down", async () => {
    answer('{"app":{}}');
    expect(await checkPublicSite(at(1), "https://site.test")).toBe("ok");
    answer("null");
    expect(await checkPublicSite(at(2), "https://site.test")).toBe("no_data");
    answer("oops", 500);
    expect(await checkPublicSite(at(3), "https://site.test")).toBe("unreachable");
    expect(await checkPublicSite(at(4), "")).toBe("not_set");
    expect(await checkPublicSite(at(5), "not a url")).toBe("unreachable");
  });
  it("asks at most once a minute", async () => {
    answer("null");
    await checkPublicSite(at(10), "https://site.test");
    await checkPublicSite(new Date(at(10).getTime() + 30_000), "https://site.test");
    expect(fetch).toHaveBeenCalledTimes(1);
  });
});
