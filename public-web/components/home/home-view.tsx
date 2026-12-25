"use client";

import Link from "next/link";
import { useState } from "react";
import { countdownExams, dateNote, myDates, myExams, noteFor, rankResults, type Ranked, type Uni } from "@/lib/catalog";
import { bnDigits } from "@/lib/dates";
import { RESULT_LABELS, type Profile, type Result } from "@/lib/eligibility";
import { GROUPS, profileOf } from "@/lib/plan";
import { useSaved } from "@/lib/use-saved";
import { Bubble, Section, Ticket } from "../bits";
import { ExamCountdown } from "../exam-countdown";
import { gpaText, ProfileForm } from "../profile-form";
import { Starter } from "./starter";
import { UniRow } from "../uni-row";

const VIEWS = [
  { key: "all", label: "সব" },
  { key: "open", label: "আবেদন চলছে" },
  { key: "yes", label: "নিশ্চিত যোগ্য" },
] as const;

const inView = (r: Ranked, view: string) => (view === "open" ? !!r.uni.open : view === "yes" ? r.result === "yes" : true);

const LEGEND: Result[] = ["yes", "maybe", "no"];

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
      <h2 id="results-h" tabIndex={-1} aria-live="polite" className="text-2xl font-bold">
        {parts.length ? parts.join(", ") : "এই জিপিএ দিয়ে কোনোটির শর্ত মিলছে না"}
      </h2>
      {matches.length > 0 ? (
        <>
          <ul className="legend mb-3" aria-label="চিহ্নের মানে">
            {LEGEND.map((r) => (
              <li key={r} className="inline-flex items-center gap-2">
                <Bubble result={r} small label={false} />
                {RESULT_LABELS[r]}
              </li>
            ))}
          </ul>
          <div role="group" aria-label="তালিকা ছোট করো" className="mb-3 flex flex-wrap gap-2">
            {VIEWS.map((v) => (
              <button key={v.key} type="button" aria-pressed={view === v.key} onClick={() => setView(v.key)} className={`chip ${view === v.key ? "active" : ""}`}>
                {v.label} ({bnDigits(matches.filter((r) => inView(r, v.key)).length)})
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
    <Section title="আবেদন চলছে" link={{ href: "/universities", label: "সব ভার্সিটি" }}>
      {open.length ? (
        <ul className="list card">
          {open.map((u) => (
            <UniRow key={u.slug} uni={u} note={u.fee?.trim() ? `ফি: ${u.fee.trim()}` : "ফি জানা যায়নি"} today={today} />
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
export function HomeView({ unis, today }: { unis: Uni[]; today: string }) {
  const { plan, ready } = useSaved();
  const [editing, setEditing] = useState(false);
  // On for a moment after the form is sent: the result bubbles fill like an answer sheet.
  const [fresh, setFresh] = useState(false);
  const hasRules = unis.some((u) => u.rules);
  const profile = hasRules ? profileOf(plan) : null;
  const mine = myExams(unis, plan).length > 0;
  const exams = countdownExams(unis, plan);
  const dates = myDates(unis, plan, today).slice(0, 5);
  const showForm = hasRules && (!profile || editing);
  const countdown = <ExamCountdown exams={exams} today={today} mine={mine} />;

  return (
    <div className={!ready ? "pre-hydrate" : fresh ? "fresh" : undefined}>
      {showForm ? (
        <div className="home-top">
          <section className="card card-pad" id="form">
            <h1>তুমি কোথায় কোথায় আবেদন করতে পারবে?</h1>
            <p className="muted mb-3">বিভাগ আর জিপিএ দাও। লগইন লাগে না, তথ্য শুধু তোমার ফোনেই থাকে।</p>
            <ProfileForm submitLabel="যোগ্যতা দেখাও" onSaved={() => {
                setEditing(false);
                // The form is gone after this; hand the keyboard to the answer.
                setFresh(true);
                setTimeout(() => setFresh(false), 1500);
                setTimeout(() => {
                  const h = document.getElementById("results-h");
                  h?.focus({ preventScroll: true });
                  h?.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
                });
              }} />
          </section>
          {countdown}
        </div>
      ) : (
        <>
          {profile ? (
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2" id="form">
              <h1 className="text-lg font-semibold">
                {GROUPS.find((g) => g.key === profile.group)!.label}, SSC {gpaText(profile.ssc)}, HSC {gpaText(profile.hsc)}
                {profile.secondTime && ", সেকেন্ড টাইমার"}
              </h1>
              <button type="button" className="btn" onClick={() => setEditing(true)}>
                জিপিএ বদলাও
              </button>
            </div>
          ) : (
            <h1 className="page-title mb-3">ভর্তির তারিখ, আবেদন আর নিয়ম এক জায়গায়</h1>
          )}
          {countdown}
          {hasRules && <Starter unis={unis} plan={plan} />}
        </>
      )}

      {dates.length > 0 && (
        <Section title="তোমার সামনের তারিখ" link={{ href: "/plan", label: "পুরো রুটিন" }}>
          <div className="tickets">
            {dates.map((d) => (
              <Ticket
                key={d.key}
                href={d.slug ? `/u/${d.slug}` : "/plan"}
                iso={d.when}
                title={d.title}
                meta={dateNote(d)}
                saved
              />
            ))}
          </div>
        </Section>
      )}

      {profile ? <Results unis={unis} profile={profile} today={today} /> : <OpenNow unis={unis} today={today} />}
    </div>
  );
}
