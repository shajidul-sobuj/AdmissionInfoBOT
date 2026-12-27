import { dhakaDateOf } from "./dates";
import type { PublicDocument, PublicPost } from "./data";
import { eventLabel } from "./labels";
import { postPlainText } from "./post-text";
import { sourceFor, safeExternalUrl } from "./timeline";
import type { PublicChange, PublicCycle, PublicEvent, PublicInstitution } from "./types";

/** The post's link lines ("🔗 …", "🌐 …") as links, and the text without them. */
function splitLinks(raw: string): { text: string; links: [string, string][] } {
  const links: [string, string][] = [];
  const text = raw.replace(/^(?:🔗|🌐) .*$/gmu, (line) => {
    for (const m of line.matchAll(/<a href="([^"]*)">([^<]*)<\/a>/g)) links.push([postPlainText(m[2]), postPlainText(m[1])]);
    return "";
  });
  return { text, links };
}

export type UpdateItem =
  | { kind: "post"; key: string; ts: string; date: string | null; text: string; links: { label: string; href: string }[] }
  | { kind: "notice"; key: string; ts: string | null; date: string | null; title: string; href: string }
  | {
      kind: "change";
      key: string;
      ts: string;
      date: string | null;
      title: string;
      oldText: string | null;
      newText: string | null;
      href: string | null;
    };

/**
 * Merges channel posts, public notices and applied date changes into one feed,
 * newest first (undated notices last). Pure: pages only render the result.
 */
export function buildUpdateFeed(
  input: { posts: PublicPost[]; documents: PublicDocument[]; changes: PublicChange[] },
  season: { institutions: PublicInstitution[]; cycles: PublicCycle[]; events: PublicEvent[] },
): UpdateItem[] {
  const items: UpdateItem[] = [];

  input.posts.forEach((p, i) => {
    const { text, links } = splitLinks(p.text);
    items.push({
      kind: "post",
      key: `post-${i}-${p.posted_at}`,
      ts: p.posted_at,
      date: dhakaDateOf(p.posted_at),
      text,
      links: [...links, ...(p.buttons ?? [])].flatMap(([label, url]) => {
        const href = safeExternalUrl(url);
        return href ? [{ label, href }] : [];
      }),
    });
  });

  for (const d of input.documents) {
    const href = safeExternalUrl(d.url);
    if (!href) continue;
    items.push({
      kind: "notice",
      key: `notice-${d.id}`,
      ts: d.published_at,
      date: dhakaDateOf(d.published_at),
      title: d.title?.trim() || "Notice",
      href,
    });
  }

  const instById = new Map(season.institutions.map((i) => [i.id, i]));
  const cycleById = new Map(season.cycles.map((c) => [c.id, c]));
  const eventById = new Map(season.events.map((e) => [e.id, e]));
  for (const c of input.changes) {
    if (c.entity !== "timeline_event" || (c.field !== "date" && c.field !== "end_date")) continue;
    const ev = eventById.get(c.entity_id);
    const cycle = ev && cycleById.get(ev.cycle_id);
    const inst = cycle && instById.get(cycle.institution_id);
    if (!ev || !cycle || !inst) continue;
    const name = inst.short ? `${inst.name_bn} (${inst.short})` : inst.name_bn;
    const src = sourceFor(ev, cycle, inst);
    items.push({
      kind: "change",
      key: `change-${c.id}`,
      ts: c.created_at,
      date: dhakaDateOf(c.created_at),
      title: `${name}: ${eventLabel(ev.event_type)}, ${c.field === "date" ? "date" : "last date"}`,
      oldText: c.old_value,
      newText: c.new_value,
      href: src?.href ?? null,
    });
  }

  // Stable sort: ISO timestamps compare lexically only if same format, so use epoch.
  const epoch = (ts: string | null) => {
    const t = ts ? Date.parse(ts) : NaN;
    return Number.isNaN(t) ? -Infinity : t;
  };
  return items
    .map((it, i) => ({ it, i }))
    .sort((a, b) => epoch(b.it.ts) - epoch(a.it.ts) || a.i - b.i)
    .map((x) => x.it);
}
