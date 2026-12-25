export const PAGE_SIZE = 30;

/**
 * Search text for ILIKE: trimmed, at most 60 characters, wildcards taken literally. "*" cannot be
 * escaped (PostgREST reads it as "%"), and য়, ড়, ঢ় are stored in either encoding, so those match loosely.
 */
export function cleanQuery(q: string | undefined): string {
  return (q ?? "").trim().slice(0, 60).replace(/[\\%_]/g, "\\$&").replaceAll("*", "_").replace(/[\u09dc\u09dd\u09df]|[\u09a1\u09a2\u09af]\u09bc/g, "%");
}

export function cleanPage(p: string | undefined): number {
  return p && /^[1-9]\d{0,3}$/.test(p) ? Number(p) : 1;
}
