"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { countdownExams, myDates, myExams, myUnis, noteFor, rankResults, type Notices, type Ranked, type Uni } from "@/lib/catalog";
import { bnDigits } from "@/lib/dates";
import { type Profile } from "@/lib/eligibility";
import { GROUPS, profileOf } from "@/lib/plan";
import { answer } from "@/lib/fresh";
import { useSaved } from "@/lib/use-saved";
import { IfOn } from "../app-context";
import { Bubble, Section, Ticket } from "../bits";
import { ExamCountdown } from "../exam-countdown";
import { gpaText } from "../profile-form";
import { Hero } from "./hero";
import { Starter } from "./starter";
import { MyUniCard } from "../my-uni";
import { UniRow } from "../uni-row";

const VIEWS = [
  { key: "all", label: "All" },
  { key: "yes", label: "Eligible" },
  { key: "maybe", label: "Conditional" },
  { key: "open", label: "Open now" },
] as const;

const inView = (r: Ranked, view: string) => (view === "open" ? !!r.uni.open : view === "all" || r.result === view);

function Rows({ rows, today }: { rows: Ranked[]; today: string }) {
  return (
    <ul className="list card">
      {rows.map((r, i) => (
        <UniRow key={r.uni.slug} at={i} uni={r.uni} result={r.result} note={noteFor(r)} today={today} />
      ))}
    </ul>
  );
}

function Fold({ title, rows, today }: { title: string; rows: Ranked[]; today: string }) {
  if (rows.length === 0) return null;
  return (
    <details className="fold mt-3">
      <summary>{title}</summary>
      <Rows rows={rows} today={today} />
    </details>
  );
}

function Results({ unis, profile, today }: { unis: Uni[]; profile: Profile; today: string }) {
  const [view, setView] = useState<string>("all");
  const { matches, unknown, no, yesCount, maybeCount } = rankResults(unis, profile);
  const shown = matches.filter((r) => inView(r, view));
  const others = unknown.filter((r) => r.uni.slug === "nu" || r.uni.slug === "bou");
  const parts = [
    yesCount && `${bnDigits(yesCount)}টিতে তুমি যোগ্য`,
    maybeCount && `${bnDigits(maybeCount)}টিতে শর্ত আছে`,
  ].filter(Boolean);
  return (
    <section className="section" id="results">
      <h2 id="results-h" tabIndex={-1} aria-live="polite" className="mb-3 text-2xl font-bold">
        {parts.length ? parts.join(", ") : "এই জিপিএ দিয়ে কোনোটির শর্ত মিলছে না"}
      </h2>
      {matches.length > 0 ? (
        <>
          <div role="group" aria-label="Filter results" className="card tabs tabs-count mb-3">
            {VIEWS.map((v) => (
              <button key={v.key} type="button" aria-pressed={view === v.key} onClick={() => setView(v.key)}>
                <b>
                  {(v.key === "yes" || v.key === "maybe") && <Bubble result={v.key} small label={false} />}
                  {bnDigits(matches.filter((r) => inView(r, v.key)).length)}
                </b>
                {v.label}
              </button>
            ))}
          </div>
          {shown.length > 0 ? <Rows rows={shown} today={today} /> : <p className="empty">এই ভাগে এখন কিছু নেই।</p>}
        </>
      ) : (
        <p className="mt-2">
          নিচে কোথায় কী কম পড়ছে দেখে নাও।
          {others.length > 0 && " এগুলোর নিয়মও দেখতে পারো: "}
          {others.map((r) => (
            <Link key={r.uni.slug} href={`/u/${r.uni.slug}`} className="link mr-3">
              {r.uni.name}
            </Link>
          ))}
        </p>
      )}
      <Fold title={`আরও ${bnDigits(unknown.length)}টির নিয়ম দেখে নাও`} rows={unknown} today={today} />
      <Fold title={`${bnDigits(no.length)}টিতে শর্ত মেলে না`} rows={no} today={today} />
      <p className="muted mt-3">চূড়ান্ত সিদ্ধান্ত অফিসিয়াল বিজ্ঞপ্তিতে। আবেদনের আগে মিলিয়ে নাও।</p>
    </section>
  );
}

function OpenNow({ unis, today }: { unis: Uni[]; today: string }) {
  const open = unis.filter((u) => u.open).sort((a, b) => a.open!.end.localeCompare(b.open!.end));
  return (
    <Section title="Applications open" link={{ href: "/universities", label: "All universities" }}>
      {open.length ? (
        <ul className="list card">
          {open.map((u) => (
            <UniRow key={u.slug} uni={u} note={u.fee?.trim() ? `Fee: ${u.fee.trim()}` : "ফি জানা যায়নি"} today={today} />
          ))}
        </ul>
      ) : (
        <p className="empty">এখন কোনো আবেদন চলছে না। শুরু হলে শেষ তারিখসহ এখানে দেখাবে।</p>
      )}
    </Section>
  );
}

/**
 * The top of Home. The server renders the first-visit version; a returning student's version
 * replaces it at hydration, and `pre-hydrate` keeps the wrong one from showing until then.
 */
export function HomeView({ unis, notices, today, updated, week, examsToday, children }: {
  unis: Uni[];
  notices: Notices;
  today: string;
  /** Day of the newest public update. */
  updated: string | null;
  /** Exams in the next 7 days. */
  week: number;
  examsToday: number;
  /** The nearest exams, shown under the countdown. */
  children: React.ReactNode;
}) {
  const { plan, ready } = useSaved();
  // On for a moment after the GPA is saved: the result bubbles fill like an answer sheet.
  const [fresh, setFresh] = useState(false);
  const hasRules = unis.some((u) => u.rules);
  const profile = hasRules ? profileOf(plan) : null;
  const mine = myExams(unis, plan).length > 0;
  const exams = countdownExams(unis, plan);
  const cards = myUnis(unis, plan).slice(0, 4);
  const own = myDates([], plan, today).slice(0, 2);

  useEffect(() => {
    if (!ready || !answer.fresh) return;
    const start = setTimeout(() => {
      answer.fresh = false;
      setFresh(true);
      const h = document.getElementById("results-h");
      h?.focus({ preventScroll: true });
      h?.scrollIntoView();
      setTimeout(() => setFresh(false), 1500);
    });
    return () => clearTimeout(start);
  }, [ready]);

  return (
    <div className={!ready ? "pre-hydrate" : fresh ? "fresh" : undefined}>
      <Hero unis={unis} profile={profile} hasRules={hasRules} today={today} updated={updated} week={week} examsToday={examsToday} />
      <ExamCountdown unis={unis} exams={exams} today={today} mine={mine} />
      {children}

      {profile ? (
        <div className="section flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-semibold">
            {GROUPS.find((g) => g.key === profile.group)!.label}, SSC {gpaText(profile.ssc)}, HSC {gpaText(profile.hsc)}
            {profile.secondTime && ", Second timer"}
          </h2>
          <Link href="/plan" className="btn">
            Change GPA
          </Link>
        </div>
      ) : (
        hasRules && (
          <section className="card card-pad section gpa-ask">
            <div>
              <h2>কোথায় কোথায় আবেদন করতে পারবে, দেখতে চাও?</h2>
              <p className="muted">তাহলে তোমার জিপিএ সেট করে ফেলো। লগইন লাগে না, তথ্য শুধু তোমার ফোনেই থাকে।</p>
            </div>
            <Link href="/plan" className="btn btn-primary">
              Set GPA
            </Link>
          </section>
        )
      )}
      {hasRules && <Starter unis={unis} plan={plan} />}

      {(cards.length > 0 || own.length > 0) && (
        <Section title="My routine" link={{ href: "/plan", label: "Full routine" }}>
          <ul className="tickets">
            {cards.map((c) => (
              <MyUniCard key={c.uni.slug} card={c} notice={notices[c.uni.slug]} today={today} />
            ))}
            {own.map((d) => (
              <li key={d.key}>
                <Ticket href="/plan#deadlines" iso={d.when} title={d.title} meta="My deadline" saved />
              </li>
            ))}
          </ul>
        </Section>
      )}

      {profile ? <Results unis={unis} profile={profile} today={today} /> : (
        <IfOn part="home:open">
          <OpenNow unis={unis} today={today} />
        </IfOn>
      )}
    </div>
  );
}
