import { describe, expect, it } from "vitest";
import { buildUpdateFeed } from "./updates";
import type { PublicCycle, PublicEvent, PublicInstitution } from "./types";

const inst = { id: 1, slug: "du", name_bn: "ঢাকা বিশ্ববিদ্যালয়", short: "DU", official_url: "https://du.ac.bd" } as PublicInstitution;
const cycle = { id: 10, institution_id: 1, session: "2025-26", active: true, apply_url: null, admit_url: null, result_url: null } as PublicCycle;
const ev = { id: 100, cycle_id: 10, event_type: "exam", date: "2026-12-30", document: null } as unknown as PublicEvent;
const season = { institutions: [inst], cycles: [cycle], events: [ev] };

const change = (id: number, o: Partial<{ entity: string; field: string; old_value: string | null; new_value: string | null; created_at: string; entity_id: number }> = {}) => ({
  id, entity: "timeline_event", entity_id: 100, field: "date", old_value: "2026-12-20", new_value: "2026-12-30", created_at: "2026-12-24T01:00:00Z", ...o,
});

describe("buildUpdateFeed", () => {
  it("merges posts, notices, changes newest first", () => {
    const feed = buildUpdateFeed(
      {
        posts: [{ text: "পোস্ট", posted_at: "2026-12-22T10:00:00Z" }],
        documents: [{ id: 1, url: "https://x.test/n.pdf", title: "নোটিশ", published_at: "2026-12-23T10:00:00Z" }],
        changes: [change(5)],
      },
      season,
    );
    expect(feed.map((i) => i.kind)).toEqual(["change", "notice", "post"]);
  });

  it("puts undated notices last and keeps order stable", () => {
    const feed = buildUpdateFeed(
      { posts: [], documents: [{ id: 1, url: "https://x.test/a", title: null, published_at: null }, { id: 2, url: "https://x.test/b", title: "খ", published_at: "2026-01-01T00:00:00Z" }], changes: [] },
      season,
    );
    expect(feed.map((i) => i.key)).toEqual(["notice-2", "notice-1"]);
  });

  it("drops notices without a safe link and changes with unknown events", () => {
    const feed = buildUpdateFeed(
      {
        posts: [],
        documents: [{ id: 1, url: "javascript:alert(1)", title: "x", published_at: null }],
        changes: [change(1, { entity_id: 999 }), change(2, { entity: "unit" }), change(3, { field: "time_text" })],
      },
      season,
    );
    expect(feed).toEqual([]);
  });

  it("keeps a non-ISO old_value as text and carries the source link", () => {
    const [item] = buildUpdateFeed(
      { posts: [], documents: [], changes: [change(1, { old_value: "পরে জানানো হবে", new_value: null })] },
      season,
    );
    expect(item).toMatchObject({
      kind: "change",
      title: "ঢাকা বিশ্ববিদ্যালয় (DU): Admission test, date",
      oldText: "পরে জানানো হবে",
      newText: null,
      href: "https://du.ac.bd/",
    });
  });

  it("shows the Dhaka date for timestamps", () => {
    const [item] = buildUpdateFeed(
      { posts: [{ text: "x", posted_at: "2026-12-24T19:00:00Z" }], documents: [], changes: [] },
      season,
    );
    expect(item.date).toBe("2026-12-25");
  });

  it("keeps the link buttons of a channel post, without unsafe ones", () => {
    const [item] = buildUpdateFeed(
      {
        posts: [
          {
            text: "পোস্ট",
            posted_at: "2026-12-22T10:00:00Z",
            buttons: [["আবেদন করো", "https://x.test/apply"], ["খারাপ", "javascript:alert(1)"]],
          },
        ],
        documents: [],
        changes: [],
      },
      season,
    );
    expect(item).toMatchObject({ links: [{ label: "আবেদন করো", href: "https://x.test/apply" }] });
  });

  it("takes the links out of the post text", () => {
    const raw =
      '📌 <b>খবর</b>\n\n🔗 অফিসিয়াল: <a href="https://x.test/n?a=1&amp;b=2">আবেদন করো</a> | <a href="javascript:alert(1)">খারাপ</a>\n🌐 ওয়েবসাইট: <a href="https://s.test/u/du">বিস্তারিত দেখো</a>\n\n🎓 <a href="https://t.me/x">Admission</a>';
    const [item] = buildUpdateFeed(
      { posts: [{ text: raw, posted_at: "2026-12-22T10:00:00Z" }], documents: [], changes: [] },
      season,
    );
    expect(item).toMatchObject({
      links: [
        { label: "আবেদন করো", href: "https://x.test/n?a=1&b=2" },
        { label: "বিস্তারিত দেখো", href: "https://s.test/u/du" },
      ],
    });
    expect(item.kind === "post" && item.text).not.toContain("অফিসিয়াল");
  });
});
