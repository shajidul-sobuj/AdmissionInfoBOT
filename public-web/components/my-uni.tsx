"use client";

import Link from "next/link";
import { examDates, type MyUni, type Notices } from "@/lib/catalog";
import { formatDayBn, formatTimeBn } from "@/lib/dates";
import { Ext, Stub } from "./bits";
import { SaveButton } from "./save-button";

/** A saved university on one card: exam day on the left; name, application and anything new on the right. */
export function MyUniCard({ card: { uni, exams, end, admit }, notice, today }: { card: MyUni; notice?: Notices[string]; today: string }) {
  const first = exams[0];
  const last = end && formatDayBn(end);
  return (
    <li className="ticket saved">
      {first ? (
        <Stub iso={first.date < today ? today : first.date} />
      ) : (
        <div className="ticket-stub">
          <div className="ticket-wd text-center">পরীক্ষার তারিখ আসেনি</div>
        </div>
      )}
      <div className="ticket-body">
        <div className="ticket-top">
          <Link href={`/u/${uni.slug}`} className="flex min-h-11 flex-1 items-center hover:underline">
            <span className="ticket-name">{uni.name}</span>
          </Link>
          <SaveButton slug={uni.slug} name={uni.short ?? uni.name} />
        </div>
        {first && (
          <p className="exam-dates">
            Exam: {examDates(exams)}
            {exams.length === 1 && first.time && `, ${formatTimeBn(first.time)}`}
          </p>
        )}
        <p className={`text-sm ${end && end <= today ? "text-danger" : "muted"}`}>
          {!end || !last
            ? "আবেদন এখন চলছে না"
            : end <= today
              ? "আবেদনের আজই শেষ দিন"
              : `আবেদন চলছে, শেষ ${last.day} ${last.month}`}
        </p>
        {admit &&
          (admit.url ? <Ext href={admit.url}>Download admit card</Ext> : <p className="text-sm font-semibold">প্রবেশপত্র দেওয়া শুরু হয়েছে</p>)}
        {notice && <Ext href={notice.href}>New notice: {notice.title}</Ext>}
      </div>
    </li>
  );
}
