import type { InstitutionDetail } from "./data";
import { formatDayBn } from "./dates";
import { stageOf } from "./stage";
import { buildTimeline, newestActiveCycles } from "./timeline";

const NONE = "এখনো আসেনি";

function facts(d: InstitutionDetail, today: string): [string, string][] {
  const { past, upcoming } = buildTimeline({ ...d, institutions: [d.inst] }, today);
  const rows = [...past, ...upcoming].flatMap((g) => g.rows);
  const cycle = newestActiveCycles(d.cycles).get(d.inst.id);
  const ahead = (type: string) => rows.find((r) => r.event.event_type === type && r.status !== "past");
  const day = (r: (typeof rows)[number] | undefined) =>
    r ? `${formatDayBn(r.event.date!).full}${r.unit ? ` (${r.unit.name_bn})` : ""}` : NONE;
  const text = (s: string | null | undefined) => s?.trim() || NONE;
  return [
    ["এখনকার অবস্থা", stageOf(rows, today).label],
    ["আবেদনের শেষ দিন", day(ahead("application_deadline"))],
    ["পরের পরীক্ষা", day(ahead("exam"))],
    ["আবেদন ফি", text(cycle?.application_fee_bn)],
    ["যোগ্যতা", text(cycle?.eligibility_bn)],
    ["পরীক্ষার ধরন", text(cycle?.exam_pattern_bn)],
    ["নেগেটিভ মার্কিং", text(cycle?.negative_marking_bn)],
    ["সেকেন্ড টাইম", text(cycle?.second_time_bn)],
    ["পরীক্ষাকেন্দ্র", text(cycle?.exam_centers_bn)],
  ];
}

export function compareRows(a: InstitutionDetail, b: InstitutionDetail, today: string) {
  const right = facts(b, today);
  return facts(a, today).map(([label, value], i) => ({ label, a: value, b: right[i][1] }));
}
