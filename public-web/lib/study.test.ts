import { describe, expect, it } from "vitest";
import { SUBJECTS } from "./hsc";
import { DEFAULT_STUDY, buildStudyPlan, chaptersOf, parseStudy, type Topic } from "./study";
import { planRows, wrap } from "./study-card";

const today = "2026-12-25";
const topic = (id: string, doneOn: string | null = null): Topic => ({ id, text: id, subject: id[0], doneOn });
const list = (s: string, n: number) => Array.from({ length: n }, (_, i) => topic(`${s}${i + 1}`));
const ids = (days: { topics: Topic[] }[]) => days.map((d) => d.topics.map((t) => t.id));

describe("chapter lists", () => {
  it("have unique ids, no blank or leftover chapter number", () => {
    const all = SUBJECTS.flatMap(chaptersOf);
    expect(new Set(all.map((c) => c.id)).size).toBe(all.length);
    for (const c of all) expect(c.text).toMatch(/^(?!.*(অধ্যায়|পাঠ-|\(\))).{2,}$/);
  });
  it("every group has its own subjects", () => {
    for (const g of ["science", "humanities", "business"] as const)
      expect(SUBJECTS.filter((s) => s.groups.includes(g)).length).toBeGreaterThanOrEqual(8);
  });
  it("keeps the ids students already have stored", () => {
    expect(chaptersOf(SUBJECTS.find((s) => s.id === "phy")!)[1]).toMatchObject({ id: "phy1-2", text: "ভেক্টর" });
  });
});

describe("parseStudy", () => {
  it("gives the default for nothing, bad JSON or another version", () => {
    for (const raw of [null, "{x", "[]", '{"v":2}']) expect(parseStudy(raw)).toEqual(DEFAULT_STUDY);
  });
  it("drops what it does not know", () => {
    const raw = JSON.stringify({ v: 1, group: "x", subjects: ["phy", "nope", "phy", 3], done: { "phy1-1": "", "phy1-2": today, "phy1-3": "soon", "phy1-4": 5 }, deadline: "2027-02-31" });
    expect(parseStudy(raw)).toEqual({ v: 1, group: null, subjects: ["phy"], done: { "phy1-1": "", "phy1-2": today }, deadline: null, start: null });
  });
});

describe("buildStudyPlan", () => {
  it("keeps the last fifth of the days for revision and mixes subjects", () => {
    const p = buildStudyPlan([...list("a", 4), ...list("b", 4)], "2027-01-04", today)!;
    expect(p.revision).toEqual({ from: "2027-01-02", to: "2027-01-03" });
    expect(ids(p.days)).toEqual([["a1"], ["b1"], ["a2"], ["b2"], ["a3"], ["b3"], ["a4"], ["b4"]]);
    expect(p.days[0]).toMatchObject({ from: today, to: today });
    expect(p.days.at(-1)!.to).toBe("2027-01-01");
  });
  it("reads the 1st paper of a subject before the 2nd", () => {
    const [a1, a2, a3, a4] = list("a", 4);
    const p = buildStudyPlan([{ ...a1, paper: "1st paper" }, { ...a2, paper: "1st paper" }, { ...a3, paper: "2nd paper" }, { ...a4, paper: "2nd paper" }, topic("b1")], "2027-01-04", today)!;
    expect(ids(p.days).flat()).toEqual(["a1", "a2", "b1", "a3", "a4"]);
  });
  it("puts several chapters on a day when there are more chapters than days", () => {
    const p = buildStudyPlan(list("a", 20), "2027-01-04", today)!;
    expect(p.perDay).toBe(3);
    expect(p.days).toHaveLength(8);
    expect(p.days.flatMap((d) => d.topics)).toHaveLength(20);
  });
  it("gives a chapter several days when there is time", () => {
    const p = buildStudyPlan(list("a", 2), "2027-01-04", today)!;
    expect(p.days.map((d) => [d.from, d.to])).toEqual([["2026-12-25", "2026-12-28"], ["2026-12-29", "2027-01-01"]]);
  });
  it("what was read today stays on today's list and pulls nothing new in", () => {
    const before = buildStudyPlan(list("a", 16), "2027-01-04", today)!;
    expect(ids(before.days)[0]).toEqual(["a1", "a2"]);
    const after = buildStudyPlan([topic("a1", today), ...list("a", 16).slice(1)], "2027-01-04", today)!;
    expect(ids(after.days)[0]).toEqual(["a1", "a2"]);
    expect(after.left).toBe(15);
  });
  it("reading ahead today does not spill finished chapters into tomorrow", () => {
    const t = list("a", 8).map((x, i) => (i < 3 ? { ...x, doneOn: today } : x));
    const p = buildStudyPlan(t, "2027-01-04", today)!;
    expect(ids(p.days)[0]).toEqual(["a1", "a2", "a3"]);
    expect(p.days.slice(1).flatMap((d) => d.topics).every((x) => x.doneOn === null)).toBe(true);
  });
  it("skips what was finished before, and plans the missed ones again", () => {
    const p = buildStudyPlan([topic("a1", ""), topic("a2", "2026-12-20"), topic("a3")], "2026-12-27", today)!;
    expect(ids(p.days)).toEqual([["a3"]]);
    expect(p.revision).toBeNull();
  });
  it("a chapter spread over days keeps its last day until then", () => {
    const five = list("a", 5);
    const until = (now: string) => buildStudyPlan(five, "2027-01-24", now, today)!.days[0];
    expect(until(today)).toMatchObject({ from: today, to: "2026-12-28" });
    expect(until("2026-12-27")).toMatchObject({ from: "2026-12-27", to: "2026-12-28", topics: [{ id: "a1" }] });
    expect(until("2026-12-28")).toMatchObject({ from: "2026-12-28", to: "2026-12-28" });
    // Not finished in time: it gets a new last day instead of one that has passed.
    expect(until("2026-12-29").to > "2026-12-29").toBe(true);
    expect(until("2026-12-29").to).toBe(until("2026-12-30").to);
  });
  it("counts from the day after the last finished chapter", () => {
    const [a1, ...rest] = list("a", 5);
    const p = buildStudyPlan([{ ...a1, doneOn: "2026-12-26" }, ...rest], "2027-01-24", "2026-12-28", today)!;
    expect(p.days[0]).toMatchObject({ from: "2026-12-28", topics: [{ id: "a2" }] });
    expect(p.days[0].to).toBe(buildStudyPlan(rest, "2027-01-24", "2026-12-27")!.days[0].to);
  });
  it("the load counts only what is still to read", () => {
    const t = list("a", 20).map((x, i) => (i < 4 ? { ...x, doneOn: today } : x));
    expect(buildStudyPlan(t, "2027-02-28", today)!.perDay).toBe(1);
  });
  it("revision starts tomorrow when the last chapter is finished today", () => {
    expect(buildStudyPlan([topic("a1", today)], "2027-01-04", today)!.revision).toEqual({ from: "2026-12-26", to: "2027-01-03" });
    expect(buildStudyPlan([topic("a1", today)], "2026-12-26", today)!.revision).toBeNull();
  });
  it("needs a day to study", () => {
    expect(buildStudyPlan(list("a", 2), today, today)).toBeNull();
    expect(buildStudyPlan(list("a", 2), "2026-12-01", today)).toBeNull();
    expect(buildStudyPlan(list("a", 2), "2026-12-26", today)!.days).toHaveLength(1);
  });
  it("with everything done only revision is left", () => {
    expect(buildStudyPlan([topic("a1", "")], "2027-01-04", today)).toMatchObject({ days: [], left: 0, revision: { from: today, to: "2027-01-03" } });
  });
});

describe("planRows", () => {
  it("lists every day in order with its chapters, then the revision days", () => {
    const p = buildStudyPlan([topic("a1", today), { ...topic("a2"), paper: "1st paper" }], "2027-01-04", today)!;
    expect(planRows(p)).toEqual([
      { when: "২৫ ডিসে", items: [{ text: "a1", from: "a", done: true }] },
      { when: "২৯ ডিসে থেকে ১ জানু", items: [{ text: "a2", from: "a, 1st paper", done: false }] },
      { when: "২ জানু থেকে ৩ জানু", items: [{ text: "Revision", from: "", done: false }] },
    ]);
  });
  it("leaves nothing out of a long plan", () => {
    const p = buildStudyPlan(list("a", 200), "2027-02-28", today)!;
    expect(planRows(p).flatMap((r) => r.items)).toHaveLength(201);
  });
});

it("wrap cuts a word that is wider than the page", () => {
  const g = { measureText: (t: string) => ({ width: [...t].length }) } as unknown as CanvasRenderingContext2D;
  expect(wrap(g, "ab cd efghijklm n", 5)).toEqual(["ab cd", "efghi", "jklm", "n"]);
});
