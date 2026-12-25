import { isEnrolment, selectApplying } from "./home";
import { safeExternalUrl, type SourceLink, type TimelineRow } from "./timeline";
import type { PublicCycle } from "./types";

export type Step = {
  key: "start" | "deadline" | "admit" | "exam" | "result";
  label: string;
  /** Sorted; `end` only for a range of days. */
  dates: { date: string; end: string | null }[];
  state: "done" | "now" | "next" | "missing";
  link: string | null;
  source: SourceLink | null;
};

const TYPES: Record<Step["key"], string[]> = {
  start: ["application_start", "registration"],
  deadline: ["application_deadline"],
  admit: ["admit_card", "seat_plan"],
  exam: ["exam"],
  result: ["result", "merit_list", "waiting_list"],
};

const endOf = (r: TimelineRow) => (r.event.end_date === r.event.date ? null : r.event.end_date);

/** The five steps of one admission, always in order; `rows` are this university's, past ones included. */
export function buildSteps(rows: TimelineRow[], cycle: PublicCycle, today: string): Step[] {
  const applying = selectApplying(rows, today).length > 0;
  const step = (key: Step["key"], label: string, url: string | null): Step => {
    const own = rows.filter((r) => TYPES[key].includes(r.event.event_type) && !isEnrolment(r, rows));
    let days = own.map((r) => ({ date: r.event.date!, end: endOf(r) }));
    // Some notices give the application as one range: its end is the deadline.
    if (key === "deadline" && own.length === 0) {
      days = rows
        .filter((r) => TYPES.start.includes(r.event.event_type) && endOf(r) && !isEnrolment(r, rows))
        .map((r) => ({ date: r.event.end_date!, end: null }));
    }
    const dates = [...new Map(days.map((d) => [`${d.date}${d.end}`, d])).values()].sort((a, b) => a.date.localeCompare(b.date));

    let state: Step["state"] = "next";
    if (dates.length === 0) state = "missing";
    else if (key === "start") state = dates[0].date <= today ? "done" : "next";
    else if (key === "deadline" && applying) state = "now";
    else if (dates.some((d) => d.date <= today && today <= (d.end ?? d.date))) state = "now";
    else if (dates.every((d) => (d.end ?? d.date) < today)) state = "done";
    // A link that leads nowhere yet (or no longer) only misleads.
    const live = key === "deadline" ? state === "now" : state === "now" || state === "done";
    return { key, label, dates, state, link: live ? safeExternalUrl(url) : null, source: own[0]?.source ?? null };
  };
  return [
    step("start", "Application start", null),
    step("deadline", "Application deadline", cycle.apply_url),
    step("admit", "Admit card", cycle.admit_url),
    step("exam", "Admission test", null),
    step("result", "Result", cycle.result_url),
  ];
}
