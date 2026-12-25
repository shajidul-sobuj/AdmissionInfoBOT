"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { examTitle, type UniExam } from "@/lib/catalog";
import { bnDigits, daysUntil, examStartMs, formatDayBn, formatTimeBn, rangeBn } from "@/lib/dates";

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
          <b>{bnDigits(n)}</b> {unit}
        </span>
      ))}
    </div>
  );
}

/** Countdown to the first exam of `exams` (date order) that has not started. */
export function ExamCountdown({ exams, today, mine }: { exams: UniExam[]; today: string; mine: boolean }) {
  const now = useNow();
  const next = exams.find((e) => {
    const start = examStartMs(e.date, e.time);
    return now === null || start === null ? e.date >= today : start > now;
  });
  if (!next) {
    return (
      <section className="countdown">
        <h2>সামনে কোনো পরীক্ষার তারিখ নেই</h2>
        <p>তারিখ ঘোষণা হলে এখানে কাউন্টডাউন চলবে।</p>
      </section>
    );
  }
  const start = examStartMs(next.date, next.time);
  const days = daysUntil(next.date, today);
  const d = formatDayBn(next.date);
  const left = start === null || now === null ? null : Math.floor((start - now) / 1000);
  return (
    <section className="countdown">
      <div>
        <p>{mine ? "তোমার পরের পরীক্ষা" : "পরের ভর্তি পরীক্ষা"}</p>
        <h2>
          <Link href={`/u/${next.slug}`}>{examTitle(next)}</Link>
        </h2>
        <p>{[next.endDate ? rangeBn(next.date, next.endDate) : `${d.weekday}, ${d.full}`, formatTimeBn(next.time)].filter(Boolean).join(", ")}</p>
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
          <b>আজ</b>
        </div>
      )}
    </section>
  );
}
