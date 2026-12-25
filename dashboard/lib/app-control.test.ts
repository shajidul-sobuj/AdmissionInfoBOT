import { describe, expect, it } from "vitest";
import { buildConfig, buildNotice, configToForm, emptyNoticeForm, noticeStatus, noticeToForm, type NoticeRow } from "./app-control";

const now = new Date("2026-12-25T06:00:00Z"); // 12:00 in Dhaka
const form = { ...emptyNoticeForm(now), title: " ঢাবির ফল " };
const row = (p: Partial<typeof form>) => {
  const r = buildNotice({ ...form, ...p }, now);
  if (!r.ok) throw new Error(r.error);
  return r.row;
};
const error = (p: Partial<typeof form>) => {
  const r = buildNotice({ ...form, ...p }, now);
  return r.ok ? null : r.error;
};

describe("buildNotice", () => {
  it("trims text, empties become null, times are read as Dhaka time", () => {
    expect(row({ starts_at: "2026-12-26T09:00", ends_at: "2026-12-27T09:00" })).toMatchObject({
      kind: "notice",
      place: "popup",
      title: "ঢাবির ফল",
      body: null,
      link_url: null,
      link_label: null,
      image_url: null,
      starts_at: "2026-12-26T03:00:00.000Z",
      ends_at: "2026-12-27T03:00:00.000Z",
    });
  });
  it("starts now when no start is given", () => {
    expect(row({ starts_at: "" }).starts_at).toBe(now.toISOString());
  });
  it("accepts web links and pages of the app, nothing else", () => {
    expect(row({ link_url: "https://du.ac.bd/x" }).link_url).toBe("https://du.ac.bd/x");
    expect(row({ link_url: "du.ac.bd" }).link_url).toBe("https://du.ac.bd/");
    expect(row({ link_url: "/tools/syllabus" }).link_url).toBe("/tools/syllabus");
    for (const bad of ["javascript:alert(1)", "//evil.com", "/\\evil.com", "data:text/html,x", "a b"]) {
      expect(error({ link_url: bad }), bad).toContain("লিংক");
    }
  });
  it("refuses an empty or long title, a bad image and wrong dates", () => {
    expect(error({ title: "  " })).toContain("শিরোনাম");
    expect(error({ title: "ক".repeat(121) })).toContain("শিরোনাম");
    expect(error({ image_url: "http://x.com/a.png" })).toContain("ছবি");
    expect(error({ starts_at: "2026-12-26T09:00", ends_at: "2026-12-26T09:00" })).toContain("শেষ");
    expect(error({ ends_at: "2026-12-24T09:00", starts_at: "" })).toContain("শেষ");
    expect(error({ starts_at: "20266-12-26T09:00" })).toContain("তারিখ");
    expect(error({ ends_at: "20266-12-26T09:00" })).toContain("তারিখ");
  });
  it("a saved notice opens in the form as it was typed", () => {
    const r = { id: 1, ...row({ starts_at: "2026-12-26T09:00", link_url: "/compare" }), created_at: "" } as NoticeRow;
    expect(noticeToForm(r)).toMatchObject({ starts_at: "2026-12-26T09:00", ends_at: "", link_url: "/compare" });
  });
});

it("noticeStatus", () => {
  const at = (h: number) => new Date(now.getTime() + h * 3600_000).toISOString();
  expect(noticeStatus({ active: false, starts_at: at(-1), ends_at: null }, now)).toBe("off");
  expect(noticeStatus({ active: true, starts_at: at(1), ends_at: null }, now)).toBe("scheduled");
  expect(noticeStatus({ active: true, starts_at: at(-2), ends_at: at(-1) }, now)).toBe("ended");
  expect(noticeStatus({ active: true, starts_at: at(-2), ends_at: at(1) }, now)).toBe("live");
});

describe("app config", () => {
  it("anything stored opens in the form, unknown switches are dropped", () => {
    expect(configToForm(null)).toMatchObject({ maintenance: false, hero_title: "", hidden: [] });
    expect(configToForm({ hidden: ["home:tools", "x", 3], hero_title: 5 })).toMatchObject({ hidden: ["home:tools"], hero_title: "" });
  });
  it("checks the channel link and the email", () => {
    const f = configToForm(null);
    expect(buildConfig({ ...f, channel_url: "t.me/abc" })).toMatchObject({ ok: true, row: { channel_url: "https://t.me/abc" } });
    expect(buildConfig({ ...f, channel_url: "/abc" }).ok).toBe(false);
    expect(buildConfig({ ...f, email: "no" }).ok).toBe(false);
    expect(buildConfig({ ...f, email: "a@b.com" })).toMatchObject({ ok: true, row: { email: "a@b.com" } });
  });
});
