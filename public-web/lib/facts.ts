import type { PublicCycle } from "./types";

const FACT_KEYS = [
  "application_fee_bn", "eligibility_bn", "exam_pattern_bn", "negative_marking_bn", "second_time_bn", "exam_centers_bn",
] as const;

/** The page shows stored facts that nobody has compared with an official notice yet. */
export function isUnchecked(cycle: Pick<PublicCycle, "facts_url" | (typeof FACT_KEYS)[number]>): boolean {
  return !cycle.facts_url && FACT_KEYS.some((k) => cycle[k]?.trim());
}
