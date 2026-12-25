import type { MonthGroup } from "./timeline";

export const EVENT_TYPE_LABELS: Record<string, string> = {
  application_start: "Application start",
  application_deadline: "Application deadline",
  registration: "Registration",
  admit_card: "Admit card",
  exam: "Admission test",
  seat_plan: "Seat plan",
  result: "Result",
  merit_list: "Merit list",
  waiting_list: "Waiting list",
  other: "Other",
};

export const EVENT_GROUPS = [
  { key: "application", label: "Application", types: ["application_start", "application_deadline", "registration"] },
  { key: "admit", label: "Admit card", types: ["admit_card", "seat_plan"] },
  { key: "exam", label: "Exam", types: ["exam"] },
  { key: "result", label: "Result", types: ["result", "merit_list", "waiting_list"] },
] as const;

export const CATEGORY_LABELS: Record<string, string> = {
  public: "Public",
  gst: "GST (গুচ্ছ)",
  engineering: "Engineering",
  agri: "Agriculture",
  medical: "Medical",
  nu: "National University",
  private: "Private",
  college: "College",
  degree: "Degree",
  other: "Other",
};

export function eventLabel(type: string): string {
  return EVENT_TYPE_LABELS[type] ?? EVENT_TYPE_LABELS.other;
}

/** Keeps rows matching the event group and category; unknown keys mean "all". */
export function filterGroups(
  groups: MonthGroup[],
  type: string | undefined,
  cat: string | undefined,
): MonthGroup[] {
  const types = EVENT_GROUPS.find((g) => g.key === type)?.types as readonly string[] | undefined;
  const category = cat && cat in CATEGORY_LABELS ? cat : undefined;
  if (!types && !category) return groups;
  return groups
    .map((g) => ({
      ...g,
      rows: g.rows.filter(
        (r) =>
          (!types || types.includes(r.event.event_type)) &&
          (!category || r.inst.category === category),
      ),
    }))
    .filter((g) => g.rows.length > 0);
}
