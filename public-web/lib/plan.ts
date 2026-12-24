import { daysUntil } from "./dates";

export const PLAN_KEY = "ail.plan.v1";

export type Group = "science" | "humanities" | "business";
export const GROUPS: { key: Group; label: string }[] = [
  { key: "science", label: "বিজ্ঞান" },
  { key: "humanities", label: "মানবিক" },
  { key: "business", label: "ব্যবসায় শিক্ষা" },
];

export type PlanState = {
  v: 1;
  saved: string[];
  group: Group | null;
  ssc: number | null;
  hsc: number | null;
};

export const DEFAULT_PLAN: PlanState = { v: 1, saved: [], group: null, ssc: null, hsc: null };

const BN_TO_ASCII: Record<string, string> = {};
[..."০১২৩৪৫৬৭৮৯"].forEach((c, i) => (BN_TO_ASCII[c] = String(i)));

export function toAscii(s: string): string {
  return s.replace(/[০-৯]/g, (c) => BN_TO_ASCII[c]);
}

function isGpa(x: unknown): x is number {
  return typeof x === "number" && Number.isFinite(x) && x >= 0 && x <= 5;
}

/** Anything unexpected (bad JSON, wrong version or types, GPA out of range) resets to defaults. */
export function parsePlan(raw: string | null): PlanState {
  const fresh = (): PlanState => ({ ...DEFAULT_PLAN, saved: [] });
  if (!raw) return fresh();
  let o: unknown;
  try {
    o = JSON.parse(raw);
  } catch {
    return fresh();
  }
  if (typeof o !== "object" || o === null || Array.isArray(o)) return fresh();
  const r = o as Record<string, unknown>;
  if (r.v !== 1 || !Array.isArray(r.saved)) return fresh();
  const group = r.group ?? null;
  const ssc = r.ssc ?? null;
  const hsc = r.hsc ?? null;
  if (group !== null && !GROUPS.some((g) => g.key === group)) return fresh();
  if ((ssc !== null && !isGpa(ssc)) || (hsc !== null && !isGpa(hsc))) return fresh();
  const saved = [...new Set(r.saved.filter((s): s is string => typeof s === "string"))];
  return { v: 1, saved, group: group as Group | null, ssc, hsc };
}

/** "" -> null (cleared), a valid 0 to 5 number -> number, anything else -> undefined (invalid). */
export function parseGpa(text: string): number | null | undefined {
  const t = toAscii(text).trim();
  if (t === "") return null;
  if (!/^\d+(\.\d+)?$/.test(t)) return undefined;
  const n = Number(t);
  return isGpa(n) ? n : undefined;
}

export type Clash = { date: string; a: string; b: string; kind: "same_day" | "next_day" };

/** Exams of different institutions on the same day or on consecutive days. */
export function findClashes(rows: { slug: string; date: string; label: string }[]): Clash[] {
  const sorted = [...rows].sort((x, y) => x.date.localeCompare(y.date));
  const out: Clash[] = [];
  const seen = new Set<string>();
  for (let i = 0; i < sorted.length; i++) {
    for (let j = i + 1; j < sorted.length; j++) {
      const gap = daysUntil(sorted[j].date, sorted[i].date);
      if (gap > 1) break;
      if (sorted[i].slug === sorted[j].slug) continue;
      const clash: Clash = {
        date: sorted[i].date,
        a: sorted[i].label,
        b: sorted[j].label,
        kind: gap === 0 ? "same_day" : "next_day",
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

/** A single taka amount in free text, else null (none, or two or more different amounts). */
export function parseFeeTaka(text: string | null): number | null {
  if (!text) return null;
  const nums = toAscii(text).replace(/(\d),(?=\d)/g, "$1").match(/\d+(?:\.\d+)?/g);
  if (!nums) return null;
  const distinct = new Set(nums.map(Number));
  return distinct.size === 1 ? [...distinct][0] : null;
}
