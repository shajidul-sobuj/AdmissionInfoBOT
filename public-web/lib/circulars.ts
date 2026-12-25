export const PAGE_SIZE = 30;

/** Search text for ILIKE: trimmed, at most 60 characters, wildcards taken literally. */
export function cleanQuery(q: string | undefined): string {
  return (q ?? "").trim().slice(0, 60).replace(/[\\%_]/g, "\\$&");
}

export function cleanPage(p: string | undefined): number {
  return p && /^[1-9]\d{0,3}$/.test(p) ? Number(p) : 1;
}
