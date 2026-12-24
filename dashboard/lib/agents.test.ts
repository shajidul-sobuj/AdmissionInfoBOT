import { describe, expect, it } from "vitest";
import { AGENTS, agentStatus, cronStatus, healthFreshness, usagePercent, worstStatus } from "./agents";
import type { WorkerRunRow } from "./db-types";

const NOW = new Date("2026-12-24T06:00:00Z");

function run(status: WorkerRunRow["status"], minutesAgo: number, id = minutesAgo): WorkerRunRow {
  const t = new Date(NOW.getTime() - minutesAgo * 60_000).toISOString();
  return { id, worker: "collector", started_at: t, finished_at: t, status, stats: {}, errors: [] };
}

describe("AGENTS", () => {
  it("lists the seven agents in pipeline order, health first", () => {
    expect(AGENTS.map((a) => a.key)).toEqual([
      "health", "collector", "analyst", "editor", "reminder", "publisher", "cleanup",
    ]);
  });
});

describe("agentStatus", () => {
  it("is unknown with no runs", () => {
    expect(agentStatus([], true).status).toBe("unknown");
  });
  it("is off when disabled, whatever the runs", () => {
    expect(agentStatus([run("success", 5)], false).status).toBe("off");
  });
  it("is down when the latest run failed", () => {
    expect(agentStatus([run("failed", 5), run("success", 35)], true).status).toBe("down");
  });
  it("is degraded when the latest run is partial", () => {
    expect(agentStatus([run("partial", 5)], true).status).toBe("degraded");
  });
  it("is degraded when one of the last three runs failed", () => {
    expect(agentStatus([run("success", 5), run("failed", 35), run("success", 65)], true).status).toBe(
      "degraded",
    );
  });
  it("is ok when recent runs succeeded", () => {
    expect(agentStatus([run("success", 5), run("success", 35)], true).status).toBe("ok");
  });
  it("is quota when the latest run was partial only because the free AI limit ran out", () => {
    const r = { ...run("partial", 5), stats: { quota_exhausted: true, analyzed: 6 } };
    expect(agentStatus([r], true)).toEqual({ status: "quota", labelBn: "কোটা শেষ — বাকিগুলো পরের রানে" });
  });
  it("stays degraded when a quota-limited run also logged errors", () => {
    const r = { ...run("partial", 5), stats: { quota_exhausted: true }, errors: ["source x: timeout"] };
    expect(agentStatus([r], true).status).toBe("degraded");
  });
  it("stays degraded when a run was partial for another reason", () => {
    expect(agentStatus([{ ...run("partial", 5), stats: { quota_exhausted: false } }], true).status).toBe(
      "degraded",
    );
  });
  it("ignores skipped runs when judging", () => {
    expect(agentStatus([run("skipped", 5), run("success", 35)], true).status).toBe("ok");
  });
});

describe("cronStatus", () => {
  const ago = (m: number) => new Date(NOW.getTime() - m * 60_000).toISOString();
  it("ok under 40 minutes", () => expect(cronStatus(ago(39), NOW)).toBe("ok"));
  it("degraded from 40 to 70 minutes", () => expect(cronStatus(ago(41), NOW)).toBe("degraded"));
  it("down after 70 minutes", () => expect(cronStatus(ago(71), NOW)).toBe("down"));
  it("down when never run", () => expect(cronStatus(null, NOW)).toBe("down"));
});

describe("healthFreshness", () => {
  it("turns a stale check into unknown", () => {
    const old = new Date(NOW.getTime() - 71 * 60_000).toISOString();
    expect(healthFreshness("ok", old, NOW)).toBe("unknown");
  });
  it("keeps a fresh status", () => {
    const fresh = new Date(NOW.getTime() - 10 * 60_000).toISOString();
    expect(healthFreshness("down", fresh, NOW)).toBe("down");
  });
});

describe("worstStatus", () => {
  it("picks down over degraded over unknown over ok", () => {
    expect(worstStatus(["ok", "unknown", "degraded"])).toBe("degraded");
    expect(worstStatus(["ok", "down", "degraded"])).toBe("down");
    expect(worstStatus([])).toBe("unknown");
  });
});

describe("usagePercent", () => {
  it("reads the share from a usage detail line", () => {
    expect(usagePercent("48 MB / 1024 MB (5%) · 77 ফাইল")).toBe(5);
    expect(usagePercent("19 MB / 500 MB (4%)")).toBe(4);
  });
  it("is null for other detail text", () => {
    expect(usagePercent("documents")).toBeNull();
    expect(usagePercent("")).toBeNull();
  });
  it("caps at 100", () => expect(usagePercent("600 MB / 500 MB (120%)")).toBe(100));
});
