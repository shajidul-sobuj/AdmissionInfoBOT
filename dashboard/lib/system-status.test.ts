import { describe, expect, it } from "vitest";
import { AGENT_KEYS, type AgentKey } from "./agents";
import type { WorkerRunRow } from "./db-types";
import { currentCycle, findIssues, nextRunAt, offItems, type SystemData } from "./system-status";

const NOW = new Date("2026-12-27T12:20:00Z");
const ago = (min: number) => new Date(NOW.getTime() - min * 60_000).toISOString();

function run(worker: AgentKey, minutesAgo: number, status: WorkerRunRow["status"] = "success", stats = {}): WorkerRunRow {
  return {
    id: 1000 - minutesAgo, worker, started_at: ago(minutesAgo), finished_at: status === "running" ? null : ago(minutesAgo),
    status, stats, errors: status === "failed" ? ["TimeoutError: slow"] : [],
  };
}

function data(over: Partial<SystemData> = {}): SystemData {
  return {
    byAgent: new Map(AGENT_KEYS.map((k, i) => [k, [run(k, 20 - i)]])),
    enabled: () => true,
    health: ["gemini", "gemini-lite", "groq", "telegram", "channel", "database", "storage"].map((service) => ({
      service, status: "ok" as const, detail: "", latency_ms: 10, checked_at: ago(20),
    })),
    sources: [{ id: 1, name: "ঢাবি", enabled: true, fail_count: 0, last_error: null, last_success_at: ago(20) }],
    paused: false,
    maintenance: false,
    hiddenParts: 0,
    overduePosts: 0,
    stuckPosts: 0,
    failedPosts: 0,
    extraOff: false,
    extraLeft: 30,
    publicSite: "ok",
    readErrors: [],
    ...over,
  };
}
const keys = (d: SystemData) => findIssues(d, NOW).map((i) => i.key);

describe("findIssues", () => {
  it("finds nothing when all is well", () => {
    expect(findIssues(data(), NOW)).toEqual([]);
  });

  it("reports one problem, not nine, when the bot has not run for a while", () => {
    const old = data({
      byAgent: new Map(AGENT_KEYS.map((k) => [k, [run(k, 300)]])),
      health: [{ service: "gemini", status: "ok", detail: "", latency_ms: 1, checked_at: ago(300) }],
      overduePosts: 4,
    });
    const issues = findIssues(old, NOW);
    expect(issues.map((i) => i.key)).toEqual(["cron", "overdue"]);
    expect(issues[0].level).toBe("error");
    expect(issues[1].title).toContain("4");
  });

  it("does not call posts late while auto-post is paused or the publisher is off", () => {
    expect(keys(data({ overduePosts: 4, paused: true }))).toEqual([]);
    expect(keys(data({ overduePosts: 4, enabled: (k) => k !== "publisher" }))).toEqual([]);
  });

  it("says when the approved motivation and study posts run out, unless they are off", () => {
    expect(findIssues(data({ extraLeft: 4 }), NOW)[0]).toMatchObject({ key: "extra-left", level: "info" });
    expect(keys(data({ extraLeft: 0, extraOff: true }))).toEqual([]);
    expect(offItems(data({ extraOff: true }))[0].href).toBe("/extra-posts");
  });

  it("puts errors before warnings", () => {
    const d = data({
      publicSite: "no_data",
      sources: [{ id: 7, name: "জাবি", enabled: true, fail_count: 5, last_error: "403", last_success_at: null }],
    });
    expect(keys(d)).toEqual(["public-site", "source-7"]);
  });

  it("groups sources that failed once or twice and skips those switched off", () => {
    const s = (id: number, fail_count: number, enabled = true) => ({
      id, name: `s${id}`, enabled, fail_count, last_error: "timeout", last_success_at: ago(60),
    });
    const issues = findIssues(data({ sources: [s(1, 1), s(2, 2), s(3, 9, false)] }), NOW);
    expect(issues).toHaveLength(1);
    expect(issues[0]).toMatchObject({ key: "sources-few", level: "info" });
    expect(issues[0].detail).toBe("s1, s2");
  });

  it("names a failed agent with its error, and not one that is off", () => {
    const byAgent = new Map(data().byAgent).set("editor", [run("editor", 10, "failed")]);
    expect(findIssues(data({ byAgent }), NOW)[0]).toMatchObject({ key: "agent-editor", level: "error", detail: "TimeoutError: slow" });
    expect(keys(data({ byAgent, enabled: (k) => k !== "editor" }))).toEqual([]);
  });

  it("does not repeat failing sources as a collector problem", () => {
    const byAgent = new Map(data().byAgent).set("collector", [run("collector", 10, "partial", { sources_failed: 1 })]);
    const sources = [{ id: 7, name: "জাবি", enabled: true, fail_count: 5, last_error: "403", last_success_at: null }];
    expect(keys(data({ byAgent, sources }))).toEqual(["source-7"]);
  });

  it("reports a service that is down", () => {
    const health = data().health.map((h) => (h.service === "gemini" ? { ...h, status: "down" as const, detail: "HTTP 500" } : h));
    expect(findIssues(data({ health }), NOW)[0]).toMatchObject({ key: "service-gemini", level: "error", detail: "HTTP 500" });
  });

  it("does not call a service fine when nothing is known about it", () => {
    const health = data().health.filter((h) => h.service !== "channel").map((h) => (h.service === "telegram" ? { ...h, status: "unknown" as const } : h));
    expect(keys(data({ health }))).toEqual(["service-telegram", "service-channel"]);
  });

  it("shows the error of the run that failed, not an older one", () => {
    const byAgent = new Map(data().byAgent).set("analyst", [
      run("analyst", 10, "partial", { needs_review: 2 }), run("analyst", 40), run("analyst", 70), run("analyst", 900, "failed"),
    ]);
    const [issue] = findIssues(data({ byAgent }), NOW);
    expect(issue.detail).not.toContain("TimeoutError");
    expect(issue.detail).toContain("রিভিউ দরকার: 2");
  });

  it("says when the last run was only a test, which sends nothing", () => {
    const byAgent = new Map(data().byAgent).set("publisher", [run("publisher", 10, "success", { dry_run: true })]);
    expect(findIssues(data({ byAgent }), NOW)[0]).toMatchObject({ key: "dry-run", level: "warn" });
  });

  it("explains late posts by the hourly limit when that is the reason", () => {
    const byAgent = new Map(data().byAgent).set("publisher", [run("publisher", 10, "success", { skipped_rate_limit: 3 })]);
    expect(findIssues(data({ byAgent, overduePosts: 3 }), NOW)[0]).toMatchObject({ key: "overdue", level: "info" });
  });

  it("notices sources the collector never reaches", () => {
    const s = (id: number, last_success_at: string | null) => ({ id, name: `s${id}`, enabled: true, fail_count: 0, last_error: null, last_success_at });
    const issues = findIssues(data({ sources: [s(1, ago(20)), s(2, ago(600)), s(3, null)] }), NOW);
    expect(issues).toHaveLength(1);
    expect(issues[0]).toMatchObject({ key: "sources-old", detail: "s2, s3" });
  });

  it("never says all is well when something could not be read", () => {
    expect(findIssues(data({ readErrors: ["sources: timeout"] }), NOW)[0]).toMatchObject({ key: "read", level: "error" });
  });
});

describe("currentCycle", () => {
  it("shows which agent is working and which wait", () => {
    const byAgent = new Map(AGENT_KEYS.map((k) => [k, [run(k, 60)]]));
    byAgent.set("health", [run("health", 3), run("health", 63)]);
    byAgent.set("collector", [run("collector", 2, "running"), run("collector", 62)]);
    const c = currentCycle(byAgent, () => true, NOW);
    expect(c.running?.worker).toBe("collector");
    expect(c.steps.slice(0, 3).map((s) => s.state)).toEqual(["success", "running", "waiting"]);
  });
  it("shows the finished cycle when nothing is running", () => {
    const c = currentCycle(data().byAgent, () => true, NOW);
    expect(c.running).toBeNull();
    expect(c.steps.every((s) => s.state === "success")).toBe(true);
  });
  it("treats a run left open for over 30 minutes as stopped", () => {
    const byAgent = new Map(data().byAgent).set("collector", [run("collector", 45, "running")]);
    byAgent.set("health", [run("health", 46)]);
    const c = currentCycle(byAgent, () => true, NOW);
    expect(c.running).toBeNull();
    expect(c.steps[1].state).toBe("failed");
  });
  it("shows an agent that is off as off, not as still to come", () => {
    const byAgent = new Map(data().byAgent).set("editor", [run("editor", 21, "skipped")]);
    expect(currentCycle(byAgent, (k) => k !== "editor", NOW).steps[3].state).toBe("skipped");
  });
});

describe("nextRunAt", () => {
  it.each([
    ["2026-12-27T12:20:00Z", "2026-12-27T12:37:00.000Z"],
    ["2026-12-27T12:37:00Z", "2026-12-27T13:07:00.000Z"],
    ["2026-12-27T23:50:00Z", "2026-12-28T00:07:00.000Z"],
  ])("%s -> %s", (now, next) => expect(nextRunAt(new Date(now)).toISOString()).toBe(next));
});

describe("offItems", () => {
  it("lists everything switched off, with where to switch it on", () => {
    const d = data({
      paused: true, maintenance: true, hiddenParts: 2, enabled: (k) => k !== "reminder",
      sources: [{ id: 3, name: "কুয়েট", enabled: false, fail_count: 0, last_error: null, last_success_at: null }],
    });
    expect(offItems(d).map((o) => o.href)).toEqual(["/settings", "/public-app", "/agents", "/public-app", "/sources"]);
  });
  it("is empty when everything is on", () => expect(offItems(data())).toEqual([]));
});
