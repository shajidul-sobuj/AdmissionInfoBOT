"use client";

import Link from "next/link";
import { examDates, type MyUni, type Notices } from "@/lib/catalog";
import { formatDayBn, formatTimeBn } from "@/lib/dates";
import { Ext, Stub } from "./bits";
import { SaveButton } from "./save-button";

/** A saved university on one card: exam day on the left; name, application and anything new on the right. */
export function MyUniCard({ card: { uni, exams }, notice, today }: { card: MyUni; notice?: Notices[string]; today: string }) {
  const first = exams[0];
  const end = uni.open && formatDayBn(uni.open.end);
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
          <Link href={`/u/${uni.slug}`} className="ticket-name flex-1 hover:underline">
            {uni.name}
          </Link>
          <SaveButton slug={uni.slug} name={uni.short ?? uni.name} />
        </div>
        {first && (
          <p className="exam-dates">
            পরীক্ষা: {examDates(exams)}
            {exams.length === 1 && first.time && `, ${formatTimeBn(first.time)}`}
          </p>
        )}
        <p className={`text-sm ${uni.open && uni.open.end <= today ? "text-danger" : "muted"}`}>
          {!uni.open || !end
            ? "আবেদন এখন চলছে না"
            : uni.open.end <= today
              ? "আবেদনের আজই শেষ দিন"
              : `আবেদন চলছে, শেষ ${end.day} ${end.month}`}
        </p>
        {uni.admit &&
          (uni.admit.url ? <Ext href={uni.admit.url}>প্রবেশপত্র নামাও</Ext> : <p className="text-sm font-semibold">প্রবেশপত্র দেওয়া শুরু হয়েছে</p>)}
        {notice && <Ext href={notice.href}>নতুন নোটিশ: {notice.title}</Ext>}
      </div>
    </li>
  );
}
