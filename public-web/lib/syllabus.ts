export const SYLLABUS_KEY = "ail.syllabus.v1";

/** `on` is the day it was ticked in the study plan. */
export type SyllabusItem = { id: string; text: string; done: boolean; on?: string };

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
    const { id, text, done, on } = it as Record<string, unknown>;
    if (typeof id !== "string" || typeof text !== "string" || !text.trim() || seen.has(id)) continue;
    seen.add(id);
    out.push({ id, text, done: done === true, ...(done === true && typeof on === "string" && { on }) });
  }
  return out;
}
