import { bnDigits, daysUntil } from "./dates";
import { evaluateCycle, parseRules, resultForCode, type Profile, type Result, type Rules, type UnitResult } from "./eligibility";
import { selectApplying } from "./home";
import { eventLabel } from "./labels";
import { logoFor } from "./logos";
import { isMyExam, type ExamInput } from "./my-exams";
import { profileOf, type PlanState } from "./plan";
import { stageOf, type Stage } from "./stage";
import { buildTimeline, newestActiveCycles, safeExternalUrl, type TimelineRow } from "./timeline";

export type UniExam = ExamInput & { id: number; url: string | null };

/** A date still ahead, of any type. */
export type UniDate = {
  id: number;
  type: string;
  label: string;
  unit: string | null;
  unitCode: string | null;
  date: string;
  endDate: string | null;
  time: string | null;
  url: string | null;
};

/** One university as the browser needs it: everything on Home, the list and "আমার" comes from this. */
export type Uni = {
  slug: string;
  name: string;
  short: string | null;
  nameEn: string | null;
  category: string | null;
  aliases: string[];
  logo: string | null;
  rules: Rules | null;
  secondTimeText: string | null;
  stage: Stage;
  open: { end: string; applyUrl: string | null } | null;
  fee: string | null;
  exams: UniExam[];
  dates: UniDate[];
};

type Season = Parameters<typeof buildTimeline>[0];

const endOf = (r: TimelineRow) => r.event.end_date ?? r.event.date!;

/** Registry buckets ("অন্যান্য", "বেসরকারি বিশ্ববিদ্যালয়") are not universities. */
export const isBucket = (slug: string) => slug === "other" || slug === "private";

export function buildUnis(season: Season, today: string): Uni[] {
  const { past, upcoming } = buildTimeline(season, today);
  const all = [...past, ...upcoming].flatMap((g) => g.rows);
  const cycles = newestActiveCycles(season.cycles);

  return season.institutions
    .filter((i) => !isBucket(i.slug))
    .map((inst) => {
      const rows = all.filter((r) => r.inst.id === inst.id);
      const cycle = cycles.get(inst.id) ?? null;
      const name = inst.short ?? inst.name_bn;
      const ahead = rows.filter((r) => r.status !== "past");
      const ends = selectApplying(rows, today).map(endOf).sort();
      return {
        slug: inst.slug,
        name: inst.name_bn,
        short: inst.short,
        nameEn: inst.name_en,
        category: inst.category,
        aliases: inst.aliases,
        logo: logoFor(inst),
        rules: cycle && parseRules(cycle),
        secondTimeText: cycle?.second_time_bn ?? null,
        stage: stageOf(rows, today),
        open: ends.length ? { end: ends[0], applyUrl: safeExternalUrl(cycle?.apply_url) } : null,
        fee: cycle?.application_fee_bn ?? null,
        exams: ahead
          .filter((r) => r.event.event_type === "exam")
          .map((r) => ({
            id: r.event.id,
            slug: inst.slug,
            name,
            unitCode: r.unit?.code ?? null,
            unitName: r.unit?.name_bn ?? null,
            date: r.event.date!,
            time: r.event.time_text,
            url: r.source?.href ?? null,
          })),
        dates: ahead.map((r) => ({
          id: r.event.id,
          type: r.event.event_type,
          label: eventLabel(r.event.event_type),
          unit: r.unit?.name_bn ?? null,
          unitCode: r.unit?.code ?? null,
          date: r.event.date!,
          endDate: r.event.end_date,
          time: r.event.time_text,
          url: r.source?.href ?? null,
        })),
      };
    });
}

export type Ranked = { uni: Uni; result: Result; units: UnitResult[] };

const byName = (a: Ranked, b: Ranked) => a.uni.name.localeCompare(b.uni.name, "bn");

/** Eligible or conditional first (open applications by deadline), then unknown and not eligible apart. */
export function rankResults(unis: Uni[], p: Profile) {
  const rows: Ranked[] = unis
    .map((uni) => ({ uni, ...evaluateCycle(uni.rules, p, uni.secondTimeText) }))
    .sort(byName);
  const matches = rows
    .filter((r) => r.result === "yes" || r.result === "maybe")
    .sort((a, b) => (a.uni.open?.end ?? "9").localeCompare(b.uni.open?.end ?? "9") || byName(a, b));
  return {
    matches,
    unknown: rows.filter((r) => r.result === "unknown"),
    no: rows.filter((r) => r.result === "no"),
    yesCount: matches.filter((r) => r.result === "yes").length,
    maybeCount: matches.filter((r) => r.result === "maybe").length,
  };
}

/** One line under a university's name: how many units, or what stands in the way. */
export function noteFor({ result, units }: Ranked): string {
  if (result === "unknown") return "বিজ্ঞপ্তির নিয়ম দেখে নাও";
  const same = units.filter((u) => u.result === result);
  if (result !== "yes") return same[0].why;
  return units.length === 1 ? "আবেদন করতে পারবে" : `${bnDigits(same.length)}টি ইউনিটে যোগ্য`;
}

/** Is this unit part of the student's own routine? */
function mineIn(u: Uni, plan: PlanState) {
  const p = profileOf(plan);
  return (e: { unitCode: string | null }) =>
    isMyExam(
      { slug: u.slug, unitCode: e.unitCode },
      plan,
      p && e.unitCode !== null ? resultForCode(u.rules, e.unitCode, p, u.secondTimeText) : "unknown",
    );
}

/** The student's own exams still ahead, by date. */
export function myExams(unis: Uni[], plan: PlanState): UniExam[] {
  return unis
    .flatMap((u) => u.exams.filter(mineIn(u, plan)))
    .sort((a, b) => a.date.localeCompare(b.date));
}

/** Exams worth counting down to: the student's own, else those they qualify for, else all. */
export function countdownExams(unis: Uni[], plan: PlanState): UniExam[] {
  const own = myExams(unis, plan);
  if (own.length) return own;
  const all = unis.flatMap((u) => u.exams.map((e) => ({ u, e }))).sort((a, b) => a.e.date.localeCompare(b.e.date));
  const p = profileOf(plan);
  const only = (r: Result) =>
    p ? all.filter(({ u, e }) => e.unitCode !== null && resultForCode(u.rules, e.unitCode, p, u.secondTimeText) === r) : [];
  const [yes, maybe] = [only("yes"), only("maybe")];
  return (yes.length ? yes : maybe.length ? maybe : all).map(({ e }) => e);
}

export type MyDate = {
  key: string;
  slug: string | null;
  title: string;
  /** The day that matters now: the end of something already running. */
  when: string;
  date: string;
  endDate: string | null;
  time: string | null;
  url: string | null;
};

/** Every date of the student's own routine from today on, own deadlines included, nearest first. */
export function myDates(unis: Uni[], plan: PlanState, today: string): MyDate[] {
  const official = unis.flatMap((u) =>
    u.dates.filter(mineIn(u, plan)).map((d) => ({
      key: `event-${d.id}`,
      slug: u.slug,
      title: `${u.short ?? u.name}: ${d.label}${d.unit ? ` (${d.unit})` : ""}`,
      when: d.date < today ? (d.endDate ?? d.date) : d.date,
      date: d.date,
      endDate: d.endDate,
      time: d.time,
      url: d.url,
    })),
  );
  const own = plan.deadlines.map((d) => ({
    key: `own-${d.id}`,
    slug: null,
    title: d.title,
    when: d.date,
    date: d.date,
    endDate: null,
    time: null,
    url: d.url,
  }));
  return [...official, ...own].filter((d) => d.when >= today).sort((a, b) => a.when.localeCompare(b.when));
}

export const examTitle = (e: ExamInput) => (e.unitName ? `${e.name}, ${e.unitName}` : e.name);

/** "আজই শেষ" or "৬ দিন বাকি" */
export function daysLeft(iso: string, today: string): string {
  const n = daysUntil(iso, today);
  return n <= 0 ? "আজই শেষ" : `${bnDigits(n)} দিন বাকি`;
}
