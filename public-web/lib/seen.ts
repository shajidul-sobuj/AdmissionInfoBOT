export const SEEN_KEY = "ail.updates.seen.v1";

/** Newer than the last visit. Nothing is new on the first visit, and undated items never are. */
export function isNew(ts: string | null, seen: string | null): boolean {
  return !!ts && !!seen && Date.parse(ts) > Date.parse(seen);
}
