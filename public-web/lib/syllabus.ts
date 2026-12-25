import { daysUntil } from "./dates";

export const SYLLABUS_KEY = "ail.syllabus.v1";

export type SyllabusItem = { id: string; text: string; done: boolean };

/** Anything unexpected (bad JSON, wrong version or shape) gives an empty list; bad items are dropped. */
export function parseSyllabus(raw: string | null): SyllabusItem[] {
  if (!raw) return [];
  let o: unknown;
  try {
    o = JSON.parse(raw);
  } catch {
    return [];
  }
  if (typeof o !== "object" || o === null || Array.isArray(o)) return [];
  const r = o as Record<string, unknown>;
  if (r.v !== 1 || !Array.isArray(r.items)) return [];
  const seen = new Set<string>();
  const out: SyllabusItem[] = [];
  for (const it of r.items) {
    if (typeof it !== "object" || it === null) continue;
    const { id, text, done } = it as Record<string, unknown>;
    if (typeof id !== "string" || typeof text !== "string" || !text.trim() || seen.has(id)) continue;
    seen.add(id);
    out.push({ id, text, done: done === true });
  }
  return out;
}

/** Topics a day (or one topic every few days) needed to finish before the exam day. */
export function studyPace(left: number, exam: string, today: string): { days: number; perDay: number | null; every: number | null } | null {
  const days = daysUntil(exam, today);
  if (left <= 0 || days <= 0) return null;
  const every = Math.floor(days / left);
  return every > 1 ? { days, perDay: null, every } : { days, perDay: Math.ceil(left / days), every: null };
}
