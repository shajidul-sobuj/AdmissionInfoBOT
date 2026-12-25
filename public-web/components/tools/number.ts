import { toAscii } from "@/lib/plan";

/** "" -> null, non-negative number -> number, anything else -> undefined. */
export function parseNonNegative(text: string): number | null | undefined {
  const t = toAscii(text).trim();
  if (t === "") return null;
  if (!/^\d+(\.\d+)?$/.test(t)) return undefined;
  return Number(t);
}
