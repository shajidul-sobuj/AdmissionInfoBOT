"use client";

import Link from "next/link";
import { CalendarDays, ListChecks, ShieldCheck } from "lucide-react";
import { rankResults, type Uni } from "@/lib/catalog";
import { bnDigits, formatDayBn } from "@/lib/dates";
import type { Profile } from "@/lib/eligibility";
import { useApp } from "../app-context";

type Props = {
  unis: Uni[];
  profile: Profile | null;
  hasRules: boolean;
  today: string;
  updated: string | null;
  week: number;
  examsToday: number;
};

/** The first thing on Home: this week in one line, and the way to the student's own answer. */
export function Hero({ unis, profile, hasRules, today, updated, week, examsToday }: Props) {
  const { heroTitle, heroText } = useApp();
  const d = formatDayBn(today);
  const open = unis.filter((u) => u.open).length;
  const yes = profile ? rankResults(unis, profile).yesCount : null;
  return (
    <section className="hero">
      <div className="hero-top">
        <span>
          {d.weekday}, {d.full}
        </span>
        {updated && (
          <span className="hero-live">
            <i aria-hidden="true" />
            Updated {updated === today ? "today" : formatDayBn(updated).full}
          </span>
        )}
      </div>
      <h1>
        {heroTitle ? (
          heroTitle
        ) : week > 0 ? (
          <>
            এই সপ্তাহে <em>{bnDigits(week)}টি</em> ভর্তি পরীক্ষা
          </>
        ) : open > 0 ? (
          <>
            এখন <em>{bnDigits(open)}টি</em> ভার্সিটিতে আবেদন চলছে
          </>
        ) : (
          "ভর্তির তারিখ, আবেদন আর নিয়ম এক জায়গায়"
        )}
      </h1>
      <p>
        {heroText
          ? heroText
          : !hasRules
          ? "পরীক্ষার তারিখ, আবেদনের শেষ দিন আর অফিসিয়াল নোটিশ এক জায়গায়।"
          : profile
            ? "তোমার জিপিএ অনুযায়ী কোথায় আবেদন করতে পারবে, নিচে সাজানো আছে।"
            : "জিপিএ দিলেই দেখাবো কোন কোন ভার্সিটিতে আবেদন করতে পারবে। কোনো লগইন লাগবে না।"}
      </p>
      <ul className="hero-stats">
        <li>
          <b>{bnDigits(examsToday)}</b> Exams today
        </li>
        <li>
          <b>{bnDigits(open)}</b> Open now
        </li>
        {yes !== null && (
          <li>
            <b>{bnDigits(yes)}</b> Eligible
          </li>
        )}
      </ul>
      <div className="hero-actions">
        {!hasRules ? (
          <Link href="/universities" className="btn btn-gold">
            <ListChecks aria-hidden="true" />
            All universities
          </Link>
        ) : profile ? (
          // A plain link for the jump: it also works when #results is already in the address.
          <a href="#results" className="btn btn-gold">
            <ShieldCheck aria-hidden="true" />
            See my results
          </a>
        ) : (
          <Link href="/plan" className="btn btn-gold">
            <ShieldCheck aria-hidden="true" />
            Check eligibility
          </Link>
        )}
        <Link href="/timeline" className="btn">
          <CalendarDays aria-hidden="true" />
          Full calendar
        </Link>
      </div>
    </section>
  );
}
