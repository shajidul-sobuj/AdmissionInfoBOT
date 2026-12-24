import { describe, expect, it } from "vitest";
import { buildDispatchRequest } from "./github-dispatch";

describe("buildDispatchRequest", () => {
  it("targets the workers workflow on master", () => {
    const { url, init } = buildDispatchRequest("owner/repo", "tok123");
    expect(url).toBe("https://api.github.com/repos/owner/repo/actions/workflows/workers.yml/dispatches");
    expect(init.method).toBe("POST");
    const headers = init.headers as Record<string, string>;
    expect(headers.Authorization).toBe("Bearer tok123");
    expect(headers.Accept).toBe("application/vnd.github+json");
    expect(headers["X-GitHub-Api-Version"]).toBe("2022-11-28");
    expect(JSON.parse(init.body as string)).toEqual({ ref: "master", inputs: { dry_run: "false" } });
  });
  it("never puts the token in the body", () => {
    expect(buildDispatchRequest("o/r", "tok123").init.body).not.toContain("tok123");
  });
  it("rejects a malformed repo", () => {
    expect(() => buildDispatchRequest("owner/repo/../x", "t")).toThrow();
    expect(() => buildDispatchRequest("https://evil.com", "t")).toThrow();
  });
});
