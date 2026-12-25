import { describe, expect, it } from "vitest";
import { DEFAULT_APP, headingNotices, nextPopup, parseApp, parseNotices, safeHref, type Notice } from "./app-config";

describe("parseApp", () => {
  it("is the normal app without settings or with broken ones", () => {
    for (const raw of [null, undefined, "x", 3, [], { hidden: "all", channel_url: "javascript:x", email: 5, maintenance: "yes" }]) {
      expect(parseApp(raw)).toEqual(DEFAULT_APP);
    }
  });
  it("takes what the admin set", () => {
    expect(
      parseApp({ maintenance: true, maintenance_text: "কাল আসছি", hero_title: "H", hidden: ["/compare", 4], channel_url: "https://t.me/x", email: "a@b.com" }),
    ).toEqual({ ...DEFAULT_APP, maintenance: true, maintenanceText: "কাল আসছি", heroTitle: "H", hidden: ["/compare"], channelUrl: "https://t.me/x", email: "a@b.com" });
  });
});

it("safeHref: web links and pages of this site only", () => {
  expect(safeHref("https://a.com/")).toBe("https://a.com/");
  expect(safeHref("/timeline")).toBe("/timeline");
  for (const bad of ["//a.com", "/\\a.com", "javascript:alert(1)", "timeline", null]) expect(safeHref(bad)).toBeNull();
});

describe("notices", () => {
  const n = (id: number, p: Partial<Notice> = {}): Notice => ({
    id, ad: false, place: "popup", title: "t", body: null, href: null, linkLabel: null, image: null, daily: false,
    starts: "2026-12-20T00:00:00+00:00", ends: null, ...p,
  });
  const now = Date.parse("2026-12-25T06:00:00Z");
  const today = "2026-12-25";

  it("parses rows and drops a broken one", () => {
    const row = {
      id: 1, kind: "ad", place: "heading", title: "T", body: null, link_url: "javascript:x", link_label: null,
      image_url: "https://x.com/a.png", repeat: "daily", starts_at: "2026-12-20T00:00:00+00:00", ends_at: null,
    };
    expect(parseNotices([row, { id: 2 }, null])).toEqual([
      n(1, { ad: true, place: "heading", title: "T", image: "https://x.com/a.png", daily: true }),
    ]);
    expect(parseNotices(null)).toEqual([]);
  });
  it("one popup at a time, the newest one not seen", () => {
    expect(nextPopup([n(3), n(2)], {}, today, now)?.id).toBe(3);
    expect(nextPopup([n(3), n(2)], { 3: today }, today, now)?.id).toBe(2);
    expect(nextPopup([n(3, { place: "heading" })], {}, today, now)).toBeNull();
  });
  it("a daily one comes back the next day, a one-time one does not", () => {
    const seen = { 1: "2026-12-24", 2: "2026-12-24" };
    expect(nextPopup([n(1), n(2, { daily: true })], seen, today, now)?.id).toBe(2);
    expect(nextPopup([n(2, { daily: true })], { 2: today }, today, now)).toBeNull();
  });
  it("an old copy of the page does not show an ended notice", () => {
    const over = n(1, { ends: "2026-12-25T05:59:00+00:00" });
    const later = n(2, { starts: "2026-12-25T07:00:00+00:00" });
    expect(nextPopup([over, later], {}, today, now)).toBeNull();
    expect(headingNotices([n(4, { place: "heading", ends: over.ends }), n(5, { place: "heading" })], {}, today, now).map((x) => x.id)).toEqual([5]);
  });
});
