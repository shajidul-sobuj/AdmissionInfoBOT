"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { CalendarPlus } from "lucide-react";
import { downloadIcs } from "@/lib/calendar-file";
import { examDate, examTitle, type Uni, type UniExam } from "@/lib/catalog";
import { bnDigits, daysUntil, examStartMs, formatDayBn, formatTimeBn, rangeBn } from "@/lib/dates";
import { Logo } from "./bits";

/** Current time in ms, each second while the tab is visible; null on the server and before the first tick. */
function useNow(): number | null {
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => {
    const tick = () => {
      if (!document.hidden) setNow(Date.now());
    };
    const first = setTimeout(tick);
    const id = setInterval(tick, 1000);
    return () => {
      clearTimeout(first);
      clearInterval(id);
    };
  }, []);
  return now;
}

function Digits({ parts }: { parts: [number, string][] }) {
  return (
    <div className="digits" role="timer">
      {parts.map(([n, unit]) => (
        <span key={unit}>
          <b>{bnDigits(n)}</b>
          {unit}
        </span>
      ))}
    </div>
  );
}

/** Countdown to the first exam of `exams` (date order) that has not started. */
export function ExamCountdown({ unis, exams, today, mine }: { unis: Uni[]; exams: UniExam[]; today: string; mine: boolean }) {
  const now = useNow();
  const next = exams.find((e) => {
    const start = examStartMs(e.date, e.time);
    return now === null || start === null ? e.date >= today : start > now;
  });
  if (!next) {
    return (
      <section className="countdown card card-pad">
        <h2>সামনে কোনো পরীক্ষার তারিখ নেই</h2>
        <p>তারিখ ঘোষণা হলে এখানে কাউন্টডাউন চলবে।</p>
      </section>
    );
  }
  const start = examStartMs(next.date, next.time);
  const entry = examDate(unis, next);
  const days = daysUntil(next.date, today);
  const d = formatDayBn(next.date);
  const left = start === null || now === null ? null : Math.floor((start - now) / 1000);
  return (
    <section className="countdown card card-pad">
      <div>
        <p className="countdown-label">{mine ? "তোমার পরের পরীক্ষা" : "পরের ভর্তি পরীক্ষা"}</p>
        <div className="countdown-title">
          <Logo src={unis.find((u) => u.slug === next.slug)?.logo ?? null} name={next.name} />
          <h2>{examTitle(next)}</h2>
        </div>
        <p className="muted">{[next.endDate ? rangeBn(next.date, next.endDate) : `${d.weekday}, ${d.full}`, formatTimeBn(next.time)].filter(Boolean).join(", ")}</p>
        <div className="mt-3 flex flex-wrap gap-2">
          <Link href={`/u/${next.slug}`} className="btn btn-primary">
            বিস্তারিত
          </Link>
          {entry && (
            <button type="button" className="btn" onClick={() => downloadIcs([entry], `${next.slug}-exam.ics`)}>
              <CalendarPlus aria-hidden="true" />
              ক্যালেন্ডারে যোগ
            </button>
          )}
        </div>
      </div>
      {left !== null ? (
        <Digits
          parts={[
            [Math.floor(left / 86400), "দিন"],
            [Math.floor(left / 3600) % 24, "ঘণ্টা"],
            [Math.floor(left / 60) % 60, "মিনিট"],
            [left % 60, "সেকেন্ড"],
          ]}
        />
      ) : days > 0 ? (
        <Digits parts={[[days, "দিন বাকি"]]} />
      ) : (
        <div className="digits">
          <span>
            <b>আজ</b>
            পরীক্ষা
          </span>
        </div>
      )}
    </section>
  );
}
