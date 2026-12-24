"use client";

import { bnDigits, daysUntil, formatDayBn } from "@/lib/dates";
import { useSaved } from "@/lib/use-saved";
import { EmptyState } from "./empty-state";

export type ExamCandidate = { slug: string; name: string; date: string };

/**
 * Countdown to the next exam. `exams` are upcoming exams in date order; the
 * first one of a saved institution wins, otherwise the first overall. Saved
 * items are browser-only, so the server shows the overall next exam and this
 * switches after mount.
 */
export function ExamCountdown({ exams, today }: { exams: ExamCandidate[]; today: string }) {
  const { plan } = useSaved();
  const mine = exams.find((e) => plan.saved.includes(e.slug));
  const next = mine ?? exams[0];
  if (!next) {
    return (
      <EmptyState
        title="কোনো পরীক্ষার তারিখ নেই"
        body="পরীক্ষার তারিখ যাচাই হলে এখানে কাউন্টডাউন দেখা যাবে।"
      />
    );
  }
  const days = Math.max(0, daysUntil(next.date, today));
  const d = formatDayBn(next.date);
  return (
    <div className="border-b border-rule py-4">
      <p className="font-date text-5xl leading-tight">
        {days === 0 ? "আজ" : bnDigits(days)}
        {days > 0 && <span className="ml-2 font-sans text-lg font-normal">দিন বাকি</span>}
      </p>
      <p className="font-semibold">{next.name} · ভর্তি পরীক্ষা</p>
      <p className="text-sm text-muted">
        {d.full}, {d.weekday}
        {mine && " · আপনার সেভ করা"}
      </p>
    </div>
  );
}
