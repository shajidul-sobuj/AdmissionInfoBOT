import { daysUntil } from "./dates";
import type { Profile } from "./eligibility";
import { safeExternalUrl } from "./timeline";

export const PLAN_KEY = "ail.plan.v1";

export type Group = "science" | "humanities" | "business";
export const GROUPS: { key: Group; label: string }[] = [
  { key: "science", label: "বিজ্ঞান" },
  { key: "humanities", label: "মানবিক" },
  { key: "business", label: "ব্যবসায় শিক্ষা" },
];

export type OwnDeadline = { id: string; title: string; date: string; url: string | null };

export type PlanState = {
  v: 1;
  saved: string[];
  group: Group | null;
  ssc: number | null;
  hsc: number | null;
  secondTime: boolean;
  /** Picked unit codes per university slug. */
  units: Record<string, string[]>;
  deadlines: OwnDeadline[];
};

export const DEFAULT_PLAN: PlanState = {
  v: 1,
  saved: [],
  group: null,
  ssc: null,
  hsc: null,
  secondTime: false,
  units: {},
  deadlines: [],
};

const BN_TO_ASCII: Record<string, string> = {};
[..."০১২৩৪৫৬৭৮৯"].forEach((c, i) => (BN_TO_ASCII[c] = String(i)));

export function toAscii(s: string): string {
  return s.replace(/[০-৯]/g, (c) => BN_TO_ASCII[c]);
}

function isGpa(x: unknown): x is number {
  return typeof x === "number" && Number.isFinite(x) && x >= 1 && x <= 5;
}

export function isRealDate(iso: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(iso)) return false;
  const d = new Date(`${iso}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === iso;
}

const isString = (s: unknown): s is string => typeof s === "string";

function parseUnits(x: unknown): Record<string, string[]> {
  if (typeof x !== "object" || x === null || Array.isArray(x)) return {};
  return Object.fromEntries(
    Object.entries(x)
      .filter((e): e is [string, unknown[]] => Array.isArray(e[1]))
      .map(([slug, codes]) => [slug, codes.filter(isString)]),
  );
}

function parseDeadlines(x: unknown): OwnDeadline[] {
  if (!Array.isArray(x)) return [];
  return x.flatMap((d: Partial<OwnDeadline> | null) =>
    d && isString(d.id) && isString(d.title) && isString(d.date) && isRealDate(d.date)
      ? [{ id: d.id, title: d.title, date: d.date, url: isString(d.url) ? safeExternalUrl(d.url) : null }]
      : [],
  );
}

/** Unreadable data resets to defaults; one bad field falls back alone, so the saved list survives. */
export function parsePlan(raw: string | null): PlanState {
  const fresh = (): PlanState => ({ ...DEFAULT_PLAN, saved: [], units: {}, deadlines: [] });
  if (!raw) return fresh();
  let o: unknown;
  try {
    o = JSON.parse(raw);
  } catch {
    return fresh();
  }
  if (typeof o !== "object" || o === null || Array.isArray(o)) return fresh();
  const r = o as Record<string, unknown>;
  if (r.v !== 1) return fresh();
  return {
    v: 1,
    saved: Array.isArray(r.saved) ? [...new Set(r.saved.filter(isString))] : [],
    group: GROUPS.find((g) => g.key === r.group)?.key ?? null,
    ssc: isGpa(r.ssc) ? r.ssc : null,
    hsc: isGpa(r.hsc) ? r.hsc : null,
    secondTime: r.secondTime === true,
    units: parseUnits(r.units),
    deadlines: parseDeadlines(r.deadlines),
  };
}

/** The student's profile, once group and both GPAs are known. */
export function profileOf(p: PlanState): Profile | null {
  if (p.group === null || p.ssc === null || p.hsc === null) return null;
  return { group: p.group, ssc: p.ssc, hsc: p.hsc, secondTime: p.secondTime };
}

/** A checked deadline from the form, or what to fix. */
export function cleanDeadline(i: {
  title: string;
  date: string;
  url: string;
}): OwnDeadline | { error: string } {
  const title = i.title.trim();
  if (!title) return { error: "কীসের ডেডলাইন, সেটা লেখো" };
  if (title.length > 80) return { error: "নামটা ৮০ অক্ষরের মধ্যে লেখো" };
  if (!isRealDate(i.date)) return { error: "একটা তারিখ বাছাই করো" };
  const url = i.url.trim() ? safeExternalUrl(i.url) : null;
  if (i.url.trim() && !url) return { error: "লিংকটা https:// দিয়ে শুরু হতে হবে" };
  return { id: `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`, title, date: i.date, url };
}

/** "" -> null (cleared), a GPA from 1.00 to 5.00 -> number, anything else -> undefined (invalid). */
export function parseGpa(text: string): number | null | undefined {
  const t = toAscii(text).trim().replace(",", ".");
  if (t === "") return null;
  if (!/^\d(\.\d{1,2})?$/.test(t)) return undefined;
  const n = Number(t);
  return isGpa(n) ? n : undefined;
}

export type Clash = { date: string; a: string; b: string; kind: "same_day" | "next_day" | "range" };

/** Exams of different institutions on the same or consecutive days; "range" when one falls inside another's days. */
export function findClashes(rows: { slug: string; date: string; endDate?: string | null; label: string }[]): Clash[] {
  const sorted = [...rows].sort((x, y) => x.date.localeCompare(y.date));
  const out: Clash[] = [];
  const seen = new Set<string>();
  for (let i = 0; i < sorted.length; i++) {
    for (let j = i + 1; j < sorted.length; j++) {
      if (sorted[i].slug === sorted[j].slug) continue;
      const gap = daysUntil(sorted[j].date, sorted[i].date);
      const inside = sorted[j].date <= (sorted[i].endDate ?? sorted[i].date);
      const range = inside && (sorted[i].endDate || sorted[j].endDate);
      if (!inside && (gap > 1 || sorted[i].endDate)) continue;
      const clash: Clash = {
        date: range ? sorted[j].date : sorted[i].date,
        a: sorted[i].label,
        b: sorted[j].label,
        kind: range ? "range" : gap === 0 ? "same_day" : "next_day",
      };
      const key = `${clash.date}|${clash.a}|${clash.b}|${clash.kind}`;
      if (!seen.has(key)) {
        seen.add(key);
        out.push(clash);
      }
    }
  }
  return out;
}

const AMOUNT = String.raw`(\d+(?:\.\d+)?)`;
const MARKER = String.raw`(?:টাকা|(?<![a-z])tk\.?|(?<![a-z])taka|৳)`;
const AMOUNT_THEN_MARKER = new RegExp(`${AMOUNT}\\s*${MARKER}`, "gi");
const MARKER_THEN_AMOUNT = new RegExp(`${MARKER}\\s*${AMOUNT}`, "gi");

/**
 * A single taka amount in free text, else null (none, or two or more different
 * amounts). Only numbers adjacent to a taka marker (টাকা / tk / taka / ৳) count.
 */
export function parseFeeTaka(text: string | null): number | null {
  if (!text) return null;
  const t = toAscii(text).replace(/(\d),(?=\d)/g, "$1");
  let nums = [...t.matchAll(AMOUNT_THEN_MARKER)].map((m) => Number(m[1]));
  if (nums.length === 0) nums = [...t.matchAll(MARKER_THEN_AMOUNT)].map((m) => Number(m[1]));
  const distinct = new Set(nums);
  return distinct.size === 1 ? [...distinct][0] : null;
}

/** Undo of a removal: back in its old place with its picked units; everything else stays as it is now. */
export function resave(now: PlanState, slug: string, before: PlanState): PlanState {
  if (now.saved.includes(slug)) return now;
  const saved = [...now.saved];
  saved.splice(before.saved.indexOf(slug), 0, slug);
  return { ...now, saved, units: before.units[slug] ? { ...now.units, [slug]: before.units[slug] } : now.units };
}
