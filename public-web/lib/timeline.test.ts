import { describe, expect, it } from "vitest";
import { buildTimeline, sourceFor } from "./timeline";
import type {
  PublicChange,
  PublicCycle,
  PublicEvent,
  PublicInstitution,
  PublicUnit,
} from "./types";

const inst = (id: number, name_bn: string, official_url: string | null = null): PublicInstitution => ({
  id, slug: `i${id}`, name_bn, name_en: null, short: null, category: null,
  aliases: [], official_url, logo_url: null,
});
const cycle = (id: number, institution_id: number, session: string, extra: Partial<PublicCycle> = {}): PublicCycle => ({
  id, institution_id, session, active: true, apply_url: null, admit_url: null,
  result_url: null, application_fee_bn: null, eligibility_bn: null, eligibility_rules: null,
  exam_pattern_bn: null, negative_marking_bn: null, second_time_bn: null,
  exam_centers_bn: null, verified_at: null, facts_url: null, ...extra,
});
const ev = (id: number, cycle_id: number, event_type: string, date: string | null, extra: Partial<PublicEvent> = {}): PublicEvent => ({
  id, cycle_id, unit_id: null, event_type, date, end_date: null, time_text: null,
  display_bn: null, verification: "official", document: null, ...extra,
});

const institutions = [inst(1, "ঢাকা বিশ্ববিদ্যালয়", "https://du.example/"), inst(2, "বুয়েট")];
const cycles = [
  cycle(10, 1, "2025-26"),
  cycle(11, 1, "2026-27", { result_url: "https://du.example/result" }),
  cycle(20, 2, "2026-27"),
];
const units: PublicUnit[] = [{ id: 1, cycle_id: 11, code: "ka", name_bn: "ক ইউনিট" }];
const events = [
  ev(1, 11, "application_start", "2026-12-20", { end_date: "2027-01-10" }), // running
  ev(2, 20, "exam", "2026-12-01"), // past
  ev(3, 11, "exam", null), // undated
  ev(4, 20, "result", "2027-01-15", { verification: "admin_approved" }), // admin, no links
  ev(5, 11, "result", "2027-01-15", { document: null }), // private doc, result_url
  ev(6, 10, "exam", "2026-12-25"), // old cycle
  ev(7, 11, "exam", "2027-02-03", { unit_id: 1 }),
];
const today = "2026-12-24";

describe("buildTimeline", () => {
  const input = { institutions, cycles, units, events, changes: [] as PublicChange[] };
  const { past, upcoming } = buildTimeline(input, today);
  const ids = (gs: typeof past) => gs.flatMap((g) => g.rows.map((r) => r.event.id));

  it("drops undated and old-cycle events", () => {
    const all = [...ids(past), ...ids(upcoming)];
    expect(all).not.toContain(3);
    expect(all).not.toContain(6);
  });

  it("splits past from upcoming and orders by date then institution name", () => {
    expect(ids(past)).toEqual([2]);
    expect(ids(upcoming)).toEqual([1, 5, 4, 7]) // ঢাকা before বুয়েট on the same date;
    expect(upcoming[0].rows[0].status).toBe("running");
  });

  it("groups by month with Bangla labels", () => {
    expect(past.map((g) => [g.key, g.label])).toEqual([["2026-12", "ডিসেম্বর ২০২৬"]]);
    expect(upcoming.map((g) => [g.key, g.label])).toEqual([
      ["2026-12", "ডিসেম্বর ২০২৬"],
      ["2027-01", "জানুয়ারি ২০২৭"],
      ["2027-02", "ফেব্রুয়ারি ২০২৭"],
    ]);
  });

  it("attaches unit, cycle and source", () => {
    const row = upcoming[2].rows[0];
    expect(row.unit?.code).toBe("ka");
    expect(row.cycle.id).toBe(11);
    expect(upcoming[1].rows.map((r) => r.source)).toEqual([
      { href: "https://du.example/result", label: "Result link" },
      { href: null, label: "Source: checked by admin" },
    ]);
  });

  it("matches the newest applied date change; non-ISO old value stays text", () => {
    const changes: PublicChange[] = [
      { id: 1, entity: "timeline_event", entity_id: 5, field: "date", old_value: "2027-01-01", new_value: "x", created_at: "2026-12-01T00:00:00Z" },
      { id: 2, entity: "timeline_event", entity_id: 5, field: "date", old_value: "2027-01-15", new_value: "x", created_at: "2026-12-10T00:00:00Z" },
      { id: 3, entity: "timeline_event", entity_id: 4, field: "end_date", old_value: "১৫ জানুয়ারি", new_value: "x", created_at: "2026-12-10T00:00:00Z" },
      { id: 4, entity: "timeline_event", entity_id: 1, field: "time_text", old_value: "9am", new_value: "x", created_at: "2026-12-10T00:00:00Z" },
      { id: 5, entity: "cycle", entity_id: 1, field: "date", old_value: "2027-01-01", new_value: "x", created_at: "2026-12-10T00:00:00Z" },
    ];
    const t = buildTimeline({ ...input, changes }, today);
    const rows = t.upcoming.flatMap((g) => g.rows);
    const byId = (id: number) => rows.find((r) => r.event.id === id)!;
    expect(byId(5).previousDate).toEqual({ field: "date", iso: "2027-01-15", text: "2027-01-15" });
    expect(byId(4).previousDate).toEqual({ field: "end_date", iso: null, text: "১৫ জানুয়ারি" });
    expect(byId(1).previousDate).toBeNull();
    expect(byId(7).previousDate).toBeNull();
  });
});

describe("sourceFor", () => {
  const c = cycles[1];
  const i = institutions[0];

  it("uses the public document first", () => {
    const e = ev(9, 11, "result", "2027-01-01", { document: { url: "https://x.example/n.pdf", title: null } });
    expect(sourceFor(e, c, i)).toEqual({ href: "https://x.example/n.pdf", label: "Official notice" });
  });

  it("falls back to the cycle url when the document is private (null)", () => {
    expect(sourceFor(ev(5, 11, "result", "2027-01-15"), c, i)).toEqual({
      href: "https://du.example/result", label: "Result link",
    });
  });

  it("skips empty and non-http urls and tries the next step", () => {
    const bad = cycle(12, 1, "x", { apply_url: "javascript:alert(1)", admit_url: "", result_url: "not a url" });
    const e = ev(1, 12, "application_start", "2027-01-01", { document: { url: "ftp://a/b", title: null } });
    expect(sourceFor(e, bad, i)).toEqual({ href: "https://du.example/", label: "Official site" });
  });

  it("maps apply and admit groups; exam has no cycle step", () => {
    const k = cycle(13, 1, "x", { apply_url: "https://a/", admit_url: "https://b/", result_url: "https://c/" });
    const bare = inst(3, "x");
    expect(sourceFor(ev(1, 13, "registration", "2027-01-01"), k, bare)?.label).toBe("Apply link");
    expect(sourceFor(ev(1, 13, "seat_plan", "2027-01-01"), k, bare)?.label).toBe("Admit card link");
    expect(sourceFor(ev(1, 13, "waiting_list", "2027-01-01"), k, bare)?.label).toBe("Result link");
    expect(sourceFor(ev(1, 13, "exam", "2027-01-01"), k, bare)).toBeNull();
  });

  it("returns admin text without link, or null for official with nothing", () => {
    const bare = inst(3, "x");
    expect(sourceFor(ev(1, 11, "exam", "2027-01-01", { verification: "admin_approved" }), cycle(14, 3, "x"), bare))
      .toEqual({ href: null, label: "Source: checked by admin" });
    expect(sourceFor(ev(1, 11, "exam", "2027-01-01"), cycle(14, 3, "x"), bare)).toBeNull();
  });
});
