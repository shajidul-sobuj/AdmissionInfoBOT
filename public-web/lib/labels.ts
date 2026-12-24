import type { MonthGroup } from "./timeline";

// Copied unchanged from dashboard/lib/format.ts.
export const EVENT_TYPE_LABELS: Record<string, string> = {
  application_start: "আবেদন শুরু",
  application_deadline: "আবেদনের শেষ তারিখ",
  registration: "নিবন্ধন",
  admit_card: "প্রবেশপত্র",
  exam: "ভর্তি পরীক্ষা",
  seat_plan: "আসন বিন্যাস",
  result: "ফলাফল",
  merit_list: "মেধা তালিকা",
  waiting_list: "অপেক্ষমাণ তালিকা",
  other: "অন্যান্য",
};

export const EVENT_GROUPS = [
  { key: "application", label: "আবেদন", types: ["application_start", "application_deadline", "registration"] },
  { key: "admit", label: "প্রবেশপত্র", types: ["admit_card", "seat_plan"] },
  { key: "exam", label: "পরীক্ষা", types: ["exam"] },
  { key: "result", label: "ফলাফল", types: ["result", "merit_list", "waiting_list"] },
] as const;

export const CATEGORY_LABELS: Record<string, string> = {
  public: "পাবলিক",
  gst: "গুচ্ছ",
  engineering: "ইঞ্জিনিয়ারিং",
  agri: "কৃষি",
  medical: "মেডিকেল",
  nu: "জাতীয় বিশ্ববিদ্যালয়",
  private: "প্রাইভেট",
  college: "কলেজ",
  degree: "ডিগ্রি",
  other: "অন্যান্য",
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
