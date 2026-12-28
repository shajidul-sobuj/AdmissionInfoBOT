import Link from "next/link";
import { daysLeft, examDates, type Uni } from "@/lib/catalog";
import { formatDayBn } from "@/lib/dates";
import type { Result } from "@/lib/eligibility";
import { Bubble, Ext, Logo, Unchecked } from "./bits";
import { SaveButton } from "./save-button";

/** `at` is the place in the list: bubbles fill one after another. Bubble, logo, name and note, and what to do now on the right. */
export function UniRow({ uni, result, note, today, at = 0 }: { uni: Uni; result?: Result; note: string; today: string; at?: number }) {
  const exams = examDates(uni.exams);
  return (
    <li className={`uni-row ${result ? "" : "plain"}`} style={{ "--i": Math.min(at, 9) } as React.CSSProperties}>
      {result && <Bubble result={result} />}
      <Logo src={uni.logo} name={uni.short ?? uni.name} />
      <div className="min-w-0">
        <Link href={`/u/${uni.slug}`} className="list-title hover:underline">
          {uni.name}
        </Link>
        <p className="list-sub">{note}</p>
        {uni.unchecked && <Unchecked />}
        {(exams || uni.open) && <p className="exam-dates">{exams ? `Exam: ${exams}` : "পরীক্ষার তারিখ জানা যায়নি"}</p>}
      </div>
      <div className="side">
        <div className="side-text">
        {uni.open ? (
          <>
            <p className={uni.open.end <= today ? "text-danger" : ""}>
              {formatDayBn(uni.open.end).day} {formatDayBn(uni.open.end).month}, {daysLeft(uni.open.end, today)}
            </p>
            {uni.open.applyUrl && <Ext href={uni.open.applyUrl}>Apply</Ext>}
          </>
        ) : (
          <p className="list-sub">আবেদন এখন চলছে না</p>
        )}
        </div>
        <SaveButton slug={uni.slug} name={uni.short ?? uni.name} />
      </div>
    </li>
  );
}
