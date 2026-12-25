import { daysUntil } from "./dates";
import { SUBJECTS, type Subject } from "./hsc";
import { GROUPS, isRealDate, type Group } from "./plan";

export const STUDY_KEY = "ail.study.v1";

export type StudyState = {
  v: 1;
  group: Group | null;
  subjects: string[];
  /** Finished chapters: the day one was ticked in the plan, or "" when it was finished before planning. */
  done: Record<string, string>;
  /** The exam day; the plan ends the day before. */
  deadline: string | null;
};

export const DEFAULT_STUDY: StudyState = { v: 1, group: null, subjects: [], done: {}, deadline: null };

export const chaptersOf = (s: Subject) =>
  s.papers.flatMap((p, i) => p.chapters.map((text, j) => ({ id: `${s.id}${i + 1}-${j + 1}`, text, paper: p.name })));

/** Anything unexpected in storage is dropped, never thrown on. */
export function parseStudy(raw: string | null): StudyState {
  let o: unknown;
  try {
    o = JSON.parse(raw ?? "null");
  } catch {
    return DEFAULT_STUDY;
  }
  if (typeof o !== "object" || o === null) return DEFAULT_STUDY;
  const r = o as Record<string, unknown>;
  if (r.v !== 1) return DEFAULT_STUDY;
  const subjects = Array.isArray(r.subjects) ? r.subjects : [];
  const done = typeof r.done === "object" && r.done !== null ? r.done : {};
  return {
    v: 1,
    group: GROUPS.find((g) => g.key === r.group)?.key ?? null,
    subjects: SUBJECTS.filter((s) => subjects.includes(s.id)).map((s) => s.id),
    done: Object.fromEntries(Object.entries(done).filter(([, d]) => d === "" || (typeof d === "string" && isRealDate(d)))),
    deadline: typeof r.deadline === "string" && isRealDate(r.deadline) ? r.deadline : null,
  };
}

export type Topic = { id: string; text: string; subject: string; paper?: string; doneOn: string | null };
export const topicFrom = (t: Topic) => (t.paper ? `${t.subject}, ${t.paper}` : t.subject);

export type StudyDay = { from: string; to: string; topics: Topic[] };
export type StudyPlan = {
  days: StudyDay[];
  revision: { from: string; to: string } | null;
  /** Chapters still to finish. */
  left: number;
  /** Most chapters on one day. */
  perDay: number;
};

const addDays = (iso: string, n: number) => new Date(Date.parse(`${iso}T00:00:00Z`) + n * 86_400_000).toISOString().slice(0, 10);

/** Takes subjects in turn, each spread evenly over the whole time. */
function mixed(topics: Topic[]): Topic[] {
  const size = new Map<string, number>();
  for (const t of topics) size.set(t.subject, (size.get(t.subject) ?? 0) + 1);
  const seen = new Map<string, number>();
  return topics
    .map((t) => {
      const at = seen.get(t.subject) ?? 0;
      seen.set(t.subject, at + 1);
      return { t, key: (at + 0.5) / size.get(t.subject)! };
    })
    .sort((a, b) => a.key - b.key)
    .map((x) => x.t);
}

/**
 * Spreads the unfinished chapters over the days before the deadline and keeps the last fifth (at most 15 days)
 * for revision. It is made anew every day, so a missed chapter simply moves on. Chapters ticked today keep their
 * place on today's list, so finishing one does not pull the next one in.
 */
export function buildStudyPlan(topics: Topic[], deadline: string, today: string): StudyPlan | null {
  const total = daysUntil(deadline, today);
  if (total <= 0) return null;
  const current = mixed(topics.filter((t) => t.doneOn === null || t.doneOn === today));
  const queue = [...current.filter((t) => t.doneOn), ...current.filter((t) => !t.doneOn)];
  const left = queue.filter((t) => !t.doneOn).length;
  const last = addDays(today, total - 1);
  if (queue.length === 0) return { days: [], revision: { from: today, to: last }, left, perDay: 0 };

  const rest = total >= 5 ? Math.min(15, Math.floor(total / 5)) : 0;
  const study = total - rest;
  const days: StudyDay[] = [];
  queue.forEach((t, i) => {
    const start = t.doneOn ? 0 : Math.floor((i * study) / queue.length);
    const end = t.doneOn ? 0 : Math.max(start, Math.floor(((i + 1) * study) / queue.length) - 1);
    const from = addDays(today, start);
    const day = days.find((d) => d.from === from);
    if (day) day.topics.push(t);
    else days.push({ from, to: addDays(today, end), topics: [t] });
  });
  return {
    days,
    revision: rest ? { from: addDays(today, study), to: last } : null,
    left,
    perDay: Math.max(...days.map((d) => d.topics.length)),
  };
}
