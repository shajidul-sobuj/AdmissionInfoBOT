import { bnDigits, daysUntil, formatDayBn, formatTimeBn } from "./dates";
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
  /** Unit codes of the current cycle. */
  unitCodes: string[];
  stage: Stage;
  open: { end: string; applyUrl: string | null } | null;
  fee: string | null;
  exams: UniExam[];
  dates: UniDate[];
};

type Season = Parameters<typeof buildTimeline>[0];

const endOf = (r: TimelineRow) => r.event.end_date ?? r.event.date!;

const lastDay = (r: TimelineRow) => (r.event.end_date === r.event.date ? null : r.event.end_date);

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
        unitCodes: cycle ? season.units.filter((x) => x.cycle_id === cycle.id).map((x) => x.code) : [],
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
            endDate: lastDay(r),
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
          endDate: lastDay(r),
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

/** The units the student picked that still exist; a renamed unit must not hide the exam. */
export const pickedUnits = (u: Uni, plan: PlanState) =>
  (plan.units[u.slug] ?? []).filter((c) => u.unitCodes.includes(c));

/** Is this unit part of the student's own routine? */
function mineIn(u: Uni, plan: PlanState) {
  const p = profileOf(plan);
  const current = { ...plan, units: { ...plan.units, [u.slug]: pickedUnits(u, plan) } };
  return (e: { unitCode: string | null }) =>
    isMyExam(
      { slug: u.slug, unitCode: e.unitCode },
      current,
      p && e.unitCode !== null ? resultForCode(u.rules, e.unitCode, p, u.secondTimeText) : "unknown",
    );
}

/** The student's own exams still ahead, by date. */
export function myExams(unis: Uni[], plan: PlanState): UniExam[] {
  return unis
    .flatMap((u) => u.exams.filter(mineIn(u, plan)))
    .sort((a, b) => a.date.localeCompare(b.date));
}

/**
 * Exams worth counting down to: the student's own, else all but those they cannot sit or whose
 * notice does not name their group. Not knowing the rules is no reason to hide an exam.
 */
export function countdownExams(unis: Uni[], plan: PlanState): UniExam[] {
  const own = myExams(unis, plan);
  if (own.length) return own;
  const p = profileOf(plan);
  const fits = (u: Uni, e: UniExam) => {
    if (!p || e.unitCode === null) return true;
    const result = resultForCode(u.rules, e.unitCode, p, u.secondTimeText);
    if (result !== "maybe") return result !== "no";
    return u.rules!.units.some((r) => r.unit_codes.includes(e.unitCode!) && r.groups.includes(p.group));
  };
  const all = unis.flatMap((u) => u.exams.map((e) => ({ u, e }))).sort((a, b) => a.e.date.localeCompare(b.e.date));
  const fitting = all.filter(({ u, e }) => fits(u, e));
  return (fitting.length ? fitting : all).map(({ e }) => e);
}

export type MyDate = {
  key: string;
  slug: string | null;
  title: string;
  /** Title without "শেষ দিন", for a calendar entry that covers the whole range. */
  event: string;
  /** Title of the closing day, for an application given as a range. */
  closes: string | null;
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
    u.dates.filter(mineIn(u, plan)).map((d) => {
      const name = (label: string) => `${u.short ?? u.name}: ${label}${d.unit ? ` (${d.unit})` : ""}`;
      const event = name(d.label);
      const applying = d.type === "application_start" || d.type === "registration";
      const closes = d.endDate && applying ? name("আবেদনের শেষ দিন") : null;
      const running = d.endDate !== null && d.date < today;
      return {
        key: `event-${d.id}`,
        slug: u.slug,
        title: running ? (closes ?? `${event}, শেষ দিন`) : event,
        event,
        closes,
        when: running ? d.endDate! : d.date,
        date: d.date,
        endDate: d.endDate,
        time: d.time,
        url: d.url,
      };
    }),
  );
  const own = plan.deadlines.map((d) => ({
    key: `own-${d.id}`,
    slug: null,
    title: d.title,
    event: d.title,
    closes: null,
    when: d.date,
    date: d.date,
    endDate: null,
    time: null,
    url: d.url,
  }));
  return [...official, ...own].filter((d) => d.when >= today).sort((a, b) => a.when.localeCompare(b.when));
}

export const examTitle = (e: ExamInput) => (e.unitName ? `${e.name}, ${e.unitName}` : e.name);

/** What a ticket adds under the title: the time, or how long a coming range lasts. */
export const dateNote = (d: MyDate) =>
  [d.endDate && d.when === d.date ? `${formatDayBn(d.endDate).full} পর্যন্ত` : null, formatTimeBn(d.time)].filter(Boolean).join(", ");

/** "আজই শেষ" or "৬ দিন বাকি" */
export function daysLeft(iso: string, today: string): string {
  const n = daysUntil(iso, today);
  return n <= 0 ? "আজই শেষ" : `${bnDigits(n)} দিন বাকি`;
}

/** What a student with a GPA still has to set up; null when nothing is left. `pick` is where units wait. */
export function starterSteps(unis: Uni[], plan: PlanState): { saved: boolean; pick: string | null } | null {
  if (!profileOf(plan)) return null;
  const saved = unis.filter((u) => plan.saved.includes(u.slug));
  if (saved.length === 0) return { saved: false, pick: null };
  if (saved.some((u) => pickedUnits(u, plan).length > 0)) return null;
  const pick = saved.find((u) => u.unitCodes.length > 1);
  return pick ? { saved: true, pick: pick.slug } : null;
}
