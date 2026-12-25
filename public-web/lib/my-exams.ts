import type { Result } from "./eligibility";
import type { PlanState } from "./plan";

export type ExamInput = {
  slug: string;
  name: string;
  unitCode: string | null;
  unitName: string | null;
  date: string;
  /** Last day, when the exam runs over several days. */
  endDate?: string | null;
  time: string | null;
};

/**
 * Exams of the student's own routine: saved universities, limited to the picked
 * units, or without picks everything except units they cannot sit. The countdown,
 * clashes, calendar file and share image all use this one set.
 */
export function isMyExam(e: Pick<ExamInput, "slug" | "unitCode">, plan: PlanState, result: Result): boolean {
  if (!plan.saved.includes(e.slug)) return false;
  if (e.unitCode === null) return true;
  const picked = plan.units[e.slug] ?? [];
  return picked.length > 0 ? picked.includes(e.unitCode) : result !== "no";
}
