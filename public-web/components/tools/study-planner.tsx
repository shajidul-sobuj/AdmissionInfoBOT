"use client";

import { useRef, useState } from "react";
import { ChevronDown } from "lucide-react";
import { examTitle, myExams, type Uni } from "@/lib/catalog";
import { bnDigits, daysUntil, formatDayBn } from "@/lib/dates";
import { SUBJECTS, type Subject } from "@/lib/hsc";
import type { Group } from "@/lib/plan";
import { buildStudyPlan, chaptersOf, topicFrom, type StudyDay, type StudyPlan, type Topic } from "@/lib/study";
import { spanBn, studyImage, studyPdf } from "@/lib/study-card";
import { useSaved } from "@/lib/use-saved";
import { useStudy } from "@/lib/use-study";
import { useSyllabus } from "@/lib/use-syllabus";
import { Loading } from "../bits";
import { SaveFile } from "../save-file";
import { useToday } from "../stale-note";
import { OwnTopics } from "./own-topics";

const GROUP_LABELS: [Group, string][] = [
  ["science", "Science"],
  ["humanities", "Arts"],
  ["business", "Commerce"],
];
const WEEK = 7;

const dayBn = (iso: string) => {
  const d = formatDayBn(iso);
  return `${d.day} ${d.month}`;
};

function Check({ checked, onChange, text, sub }: { checked: boolean; onChange: () => void; text: string; sub?: string }) {
  return (
    <label className="flex min-h-11 items-center gap-3 py-1">
      <input type="checkbox" className="check" checked={checked} onChange={onChange} />
      <span className="min-w-0">
        <span className={checked ? "text-muted line-through" : ""}>{text}</span>
        {sub && <span className="list-sub block">{sub}</span>}
      </span>
    </label>
  );
}

function SubjectChapters({ subject }: { subject: Subject }) {
  const { study, setDone } = useStudy();
  const chapters = chaptersOf(subject);
  const done = chapters.filter((c) => c.id in study.done).length;
  const all = done === chapters.length;
  return (
    <details className="study-sub">
      <summary>
        {subject.name}
        <span className="muted font-normal">
          {bnDigits(done)}/{bnDigits(chapters.length)} done
        </span>
        <ChevronDown aria-hidden="true" />
      </summary>
      <button type="button" className="btn mb-2" onClick={() => setDone(chapters.map((c) => c.id), !all, "")}>
        {all ? "Clear all" : "Mark all done"}
        <span className="sr-only">: {subject.name}</span>
      </button>
      {subject.papers.map((p) => (
        <div key={p.name} className="mb-3">
          {p.name && <h3 className="font-semibold">{p.name}</h3>}
          <ul>
            {chapters
              .filter((c) => c.paper === p.name)
              .map((c) => (
                <li key={c.id}>
                  <Check checked={c.id in study.done} onChange={() => setDone([c.id], !(c.id in study.done), "")} text={c.text} />
                </li>
              ))}
          </ul>
        </div>
      ))}
    </details>
  );
}

function Day({ day, today, tick }: { day: StudyDay; today: string; tick: (t: Topic) => void }) {
  const now = day.from === today;
  const done = day.topics.filter((t) => t.doneOn).length;
  return (
    <section className={now ? "card card-pad" : "border-t border-rule py-3"} aria-label={now ? "Today" : spanBn(day.from, day.to)}>
      <div className="section-head !mb-1">
        <h3 className="font-semibold">
          {now ? "Today" : spanBn(day.from, day.to)}
          {now && day.to !== today && <span className="muted font-normal">, {dayBn(day.to)} পর্যন্ত</span>}
        </h3>
        {now && (
          <span className="muted">
            {bnDigits(done)}/{bnDigits(day.topics.length)} done
          </span>
        )}
      </div>
      <ul>
        {day.topics.map((t) => (
          <li key={t.id}>
            {now ? (
              <Check checked={!!t.doneOn} onChange={() => tick(t)} text={t.text} sub={topicFrom(t)} />
            ) : (
              <p className="py-1">
                {t.text} <span className="muted">({topicFrom(t)})</span>
              </p>
            )}
          </li>
        ))}
      </ul>
      {now && done === day.topics.length && <p className="text-ok mt-2 font-semibold">আজকের পড়া শেষ।</p>}
    </section>
  );
}

function PlanList({ plan, today, tick }: { plan: StudyPlan; today: string; tick: (t: Topic) => void }) {
  const [all, setAll] = useState(false);
  const [first, ...rest] = plan.days;
  const later = rest.filter((d) => daysUntil(d.from, today) < WEEK);
  const shown = all ? rest : later;
  return (
    <>
      {plan.perDay > 3 && (
        <p className="pill-warn rounded-xl p-3">
          দিনে {bnDigits(plan.perDay)}টা অধ্যায় পড়তে হবে, চাপ বেশি। কম দরকারি বিষয় বাদ দাও, বা আগে গুরুত্বপূর্ণ অধ্যায়গুলো শেষ করো।
        </p>
      )}
      {first && <Day day={first} today={today} tick={tick} />}
      {(rest.length > 0 || plan.revision) && (
        <div className="card card-pad">
          <h2 className="text-lg font-semibold">Next days</h2>
          {shown.map((d) => (
            <Day key={d.from} day={d} today={today} tick={tick} />
          ))}
          {rest.length > later.length && (
            <button type="button" className="btn my-2" aria-expanded={all} onClick={() => setAll(!all)}>
              {all ? "Show this week" : "Show full plan"}
            </button>
          )}
          {plan.revision && (
            <section className="border-t border-rule py-3" aria-label="Revision">
              <h3 className="font-semibold">{spanBn(plan.revision.from, plan.revision.to)}: Revision</h3>
              <p className="muted">নতুন কিছু না। আগের বছরের প্রশ্ন আর মডেল টেস্ট দাও, যেখানে ভুল হয় সেই অধ্যায় আবার দেখো।</p>
            </section>
          )}
        </div>
      )}
      <div className="card card-pad">
        <h2 className="text-lg font-semibold">How to study</h2>
        <ul className="mt-2 list-disc pl-5">
          <li>নতুন অধ্যায় ধরার আগে গতকালের পড়া ১০ মিনিট না দেখে মনে করার চেষ্টা করো।</li>
          <li>অধ্যায় শেষে সেটার ভর্তি পরীক্ষার পুরোনো প্রশ্ন সমাধান করো, তারপর টিক দাও।</li>
          <li>কোনো দিন বাদ গেলে চিন্তা নেই। পরদিন বাকি অধ্যায় দিয়ে প্ল্যান নিজে থেকেই নতুন করে সাজে।</li>
        </ul>
      </div>
    </>
  );
}

function Planner({ unis, today, site }: { unis: Uni[]; today: string; site: string }) {
  const { plan: saved } = useSaved();
  const { study, setGroup, setDeadline, toggleSubject, setDone } = useStudy();
  const own = useSyllabus();
  const group = study.group ?? saved.group ?? "science";
  // A subject picked under another group stays visible, so it can be taken out again.
  const offered = SUBJECTS.filter((s) => s.groups.includes(group) || study.subjects.includes(s.id));
  const picked = SUBJECTS.filter((s) => study.subjects.includes(s.id));
  const next = myExams(unis, saved).find((e) => e.date > today);

  const topics: Topic[] = [
    ...picked.flatMap((s) =>
      chaptersOf(s).map((c) => ({
        id: c.id,
        text: c.text,
        subject: s.name,
        paper: c.paper,
        doneOn: study.done[c.id] ?? null,
      })),
    ),
    ...own.items.map((i) => ({ id: i.id, text: i.text, subject: "My topics", doneOn: i.done ? (i.on ?? "") : null })),
  ];
  const plan = topics.length > 0 && study.deadline ? buildStudyPlan(topics, study.deadline, today, study.start ?? today) : null;
  // Set up once; a returning student sees today's list first.
  const [open, setOpen] = useState(!plan);
  const summary = useRef<HTMLElement>(null);
  // Without a plan there is nothing else on the page, for example after the data was deleted.
  if (!plan && !open) setOpen(true);
  const finished = topics.filter((t) => t.doneOn !== null).length;
  const missing =
    topics.length === 0
      ? "আগে অন্তত একটা বিষয় বাছাই করো।"
      : !study.deadline
        ? "পরীক্ষার দিন দিলে প্ল্যান তৈরি হবে।"
        : !plan
          ? "পরীক্ষার দিন আজকের পরে হতে হবে।"
          : null;

  const tick = (t: Topic) =>
    own.items.some((i) => i.id === t.id) ? own.toggle(t.id, today) : setDone([t.id], !t.doneOn, today);

  return (
    <>
      <details className="study-setup card px-4" open={open} onToggle={(e) => e.target === e.currentTarget && setOpen(e.currentTarget.open)}>
        <summary ref={summary} onClick={(e) => !plan && e.preventDefault()}>
          {plan ? "Edit plan" : "Make your plan"}
          {plan && <ChevronDown aria-hidden="true" />}
        </summary>

        <h2 className="mt-1 mb-2 text-lg font-semibold">1. Subjects</h2>
        <div className="seg mb-3" role="group" aria-label="Group">
          {GROUP_LABELS.map(([key, label]) => (
            <button key={key} type="button" className={group === key ? "active" : ""} aria-pressed={group === key} onClick={() => setGroup(key)}>
              {label}
            </button>
          ))}
        </div>
        <div className="flex flex-wrap gap-2">
          {offered.map((s) => {
            const on = study.subjects.includes(s.id);
            return (
              <button key={s.id} type="button" className={`chip ${on ? "active" : ""}`} aria-pressed={on} onClick={() => toggleSubject(s.id)}>
                {s.name}
              </button>
            );
          })}
        </div>

        <h2 className="mt-6 text-lg font-semibold">2. Finished chapters</h2>
        <p className="muted mb-2">যেগুলো পড়া শেষ সেগুলোতে টিক দাও। বাকিগুলো দিয়ে প্ল্যান হবে।</p>
        {picked.map((s) => (
          <SubjectChapters key={s.id} subject={s} />
        ))}
        <details className="study-sub">
          <summary>
            My topics
            <span className="muted font-normal">{own.items.length > 0 ? `${bnDigits(own.items.length)}টা` : "optional"}</span>
            <ChevronDown aria-hidden="true" />
          </summary>
          <OwnTopics />
        </details>
        <p className="muted mt-2">
          অধ্যায়ের নাম NCTB বইয়ের তালিকা ধরে সাজানো। তোমার ব্যাচের সিলেবাসে না থাকলে সেটায় টিক দিয়ে বাদ দাও।
        </p>

        <h2 className="mt-6 mb-2 text-lg font-semibold">3. Exam day</h2>
        <div className="row">
          <label className="sr-only" htmlFor="study-deadline">
            Exam day
          </label>
          <input
            id="study-deadline"
            type="date"
            className="input !w-auto"
            min={today}
            value={study.deadline ?? ""}
            onChange={(e) => setDeadline(e.target.value || null)}
          />
          {next && next.date !== study.deadline && (
            <button type="button" className="btn !h-auto !whitespace-normal text-left" onClick={() => setDeadline(next.date)}>
              {examTitle(next)}, {dayBn(next.date)}
            </button>
          )}
        </div>

        <div className="mt-4 mb-4">
          {missing ? (
            <p className="muted" role="status">
              {missing}
            </p>
          ) : (
            <button type="button" className="btn btn-primary" onClick={() => {
                setOpen(false);
                summary.current?.focus({ preventScroll: true });
                window.scrollTo({ top: 0 });
              }}>
              Show my plan
            </button>
          )}
        </div>
      </details>

      {plan && !open && (
        <>
          <div>
            <p>
              পরীক্ষার <b>{bnDigits(daysUntil(study.deadline!, today))} দিন</b> বাকি, অধ্যায় বাকি <b>{bnDigits(plan.left)}টা</b>।
            </p>
            <progress className="study-bar" value={finished} max={topics.length} aria-label="Finished chapters" />
            <p className="muted">
              {bnDigits(finished)}/{bnDigits(topics.length)} done
            </p>
          </div>
          <div className="row">
            <SaveFile label="Download PDF" fileName="study-plan.pdf" make={(font) => studyPdf(plan, study.deadline!, font, site)} />
            <SaveFile label="Save as image" fileName="study-plan.png" make={(font) => studyImage(plan, study.deadline!, font, site)} />
          </div>
          {plan.left === 0 && <p className="text-ok font-semibold">সব অধ্যায় শেষ। এখন শুধু রিভিশন।</p>}
          <PlanList plan={plan} today={today} tick={tick} />
        </>
      )}
    </>
  );
}

export function StudyPlanner(props: { unis: Uni[]; today: string; site: string }) {
  const today = useToday(props.today);
  return useStudy().ready ? <Planner {...props} today={today} /> : <Loading />;
}
