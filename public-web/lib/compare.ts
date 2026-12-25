import type { InstitutionDetail } from "./data";
import { formatDayBn, rangeBn } from "./dates";
import { buildSteps } from "./steps";
import { stageOf } from "./stage";
import { buildTimeline, newestActiveCycles } from "./timeline";

const NONE = "এখনো আসেনি";

function facts(d: InstitutionDetail, today: string): [string, string][] {
  const { past, upcoming } = buildTimeline({ ...d, institutions: [d.inst] }, today);
  const rows = [...past, ...upcoming].flatMap((g) => g.rows);
  const cycle = newestActiveCycles(d.cycles).get(d.inst.id);
  const unit = (r: (typeof rows)[number]) => (r.unit ? ` (${r.unit.name_bn})` : "");
  const over = (iso: string) => `${formatDayBn(iso).full} (শেষ হয়ে গেছে)`;
  // The nearest date still ahead, else the last one that passed.
  const deadline = () => {
    const row = rows.find((r) => r.event.event_type === "application_deadline" && r.status !== "past");
    if (row) return `${formatDayBn(row.event.date!).full}${unit(row)}`;
    const days = cycle ? buildSteps(rows, cycle, today)[1].dates.map((d) => d.date) : [];
    const next = days.find((d) => d >= today);
    return next ? formatDayBn(next).full : days.length ? over(days[days.length - 1]) : NONE;
  };
  const exam = () => {
    const exams = rows.filter((r) => r.event.event_type === "exam");
    const next = exams.find((r) => r.status !== "past");
    if (next) return `${rangeBn(next.event.date!, next.event.end_date)}${unit(next)}`;
    const last = exams.at(-1);
    return last ? over(last.event.end_date ?? last.event.date!) : NONE;
  };
  const text = (s: string | null | undefined) => s?.trim() || NONE;
  return [
    ["Status", stageOf(rows, today).label],
    ["Application deadline", deadline()],
    ["Exam", exam()],
    ["Application fee", text(cycle?.application_fee_bn)],
    ["Eligibility", text(cycle?.eligibility_bn)],
    ["Exam pattern", text(cycle?.exam_pattern_bn)],
    ["Negative marking", text(cycle?.negative_marking_bn)],
    ["Second time", text(cycle?.second_time_bn)],
    ["Exam centres", text(cycle?.exam_centers_bn)],
  ];
}

export function compareRows(a: InstitutionDetail, b: InstitutionDetail, today: string) {
  const right = facts(b, today);
  return facts(a, today).map(([label, value], i) => ({ label, a: value, b: right[i][1] }));
}
