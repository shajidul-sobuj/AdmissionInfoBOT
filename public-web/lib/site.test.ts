import { afterEach, describe, expect, it, vi } from "vitest";
import { siteUrl } from "./site";

afterEach(() => vi.unstubAllEnvs());

describe("siteUrl", () => {
  it("falls back to localhost when unset or invalid", () => {
    vi.stubEnv("NEXT_PUBLIC_SITE_URL", "");
    expect(siteUrl()).toBe("http://localhost:3000");
    vi.stubEnv("NEXT_PUBLIC_SITE_URL", "not a url");
    expect(siteUrl()).toBe("http://localhost:3000");
  });
  it("normalizes to the origin (no trailing slash or path)", () => {
    vi.stubEnv("NEXT_PUBLIC_SITE_URL", "https://example.vercel.app/");
    expect(siteUrl()).toBe("https://example.vercel.app");
  });
});
