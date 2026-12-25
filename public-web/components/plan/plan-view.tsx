"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { CalendarPlus, TriangleAlert } from "lucide-react";
import { downloadIcs } from "@/lib/calendar-file";
import { examTitle, pickedUnits, myDates, myExams, myUnis, type Notices, type Uni } from "@/lib/catalog";
import { bnDigits, formatDayBn } from "@/lib/dates";
import { answer } from "@/lib/fresh";
import { findClashes, parseFeeTaka } from "@/lib/plan";
import { useSaved } from "@/lib/use-saved";
import { Loading, Section } from "../bits";
import { MyUniCard } from "../my-uni";
import { ProfileForm } from "../profile-form";
import { Deadlines } from "./deadlines";
import { ShareCard } from "./share-card";
import { WipeButton } from "./wipe-button";

const CLASH = { same_day: "একই দিনে", next_day: "পরপর দুই দিনে", range: "একই সময়ের মধ্যে, তোমার দিনটা মিলিয়ে দেখো" };

function Fees({ unis }: { unis: Uni[] }) {
  const fees = unis.map((u) => ({ u, taka: parseFeeTaka(u.fee) }));
  const total = fees.reduce((sum, f) => sum + (f.taka ?? 0), 0);
  const unclear = fees.filter((f) => f.taka === null).length;
  return (
    <Section title="আবেদনের খরচ">
      <div className="card card-pad">
        <ul>
          {fees.map(({ u, taka }) => (
            <li key={u.slug} className="elig-row">
              <Link href={`/u/${u.slug}`} className="link">
                {u.short ?? u.name}
              </Link>
              <span className="text-right">
                {taka === null ? u.fee?.trim() || "ফি জানা যায়নি" : `${bnDigits(taka.toLocaleString("en-US"))} টাকা`}
              </span>
            </li>
          ))}
        </ul>
        {total > 0 && (
          <p className="cost-total">
            <span>মোট</span>
            <b>{bnDigits(total.toLocaleString("en-US"))} টাকা</b>
          </p>
        )}
        {unclear > 0 && (
          <p className="muted mt-2">{bnDigits(unclear)}টির ফি ইউনিটভেদে আলাদা বা জানা যায়নি, তাই মোটে ধরা হয়নি।</p>
        )}
      </div>
    </Section>
  );
}

export function PlanView({ unis, notices, today, site }: { unis: Uni[]; notices: Notices; today: string; site: string }) {
  const { plan, ready } = useSaved();
  const router = useRouter();
  const hasRules = unis.some((u) => u.rules);
  const [note, setNote] = useState("");
  const status = useRef<HTMLParagraphElement>(null);
  const saved = plan.saved.flatMap((slug) => unis.find((u) => u.slug === slug) ?? []);
  const dates = myDates(unis, plan, today);
  const cards = myUnis(unis, plan);
  const unpicked = saved.some((u) => u.unitCodes.length > 1 && pickedUnits(u, plan).length === 0);
  const exams = myExams(unis, plan);
  const clashes = findClashes(exams.map((e) => ({ slug: e.slug, date: e.date, endDate: e.endDate, label: examTitle(e) })));

  if (!ready) return <Loading />;
  return (
    <>
      <div className="card card-pad">
        <h2 className="mb-2 text-lg font-semibold">আমার জিপিএ</h2>
        <ProfileForm
          submitLabel={hasRules ? "যোগ্যতা দেখাও" : "সেভ করো"}
          onSaved={() => {
            if (hasRules) {
              answer.fresh = true;
              router.push("/#results");
              return;
            }
            setNote("সেভ হয়েছে");
            setTimeout(() => status.current?.focus());
          }}
        />
        <p ref={status} tabIndex={-1} role="status" className="muted mt-2">
          {note}
        </p>
      </div>

      {clashes.length > 0 && (
        <Section title="পরীক্ষা গায়ে গায়ে পড়েছে">
          <ul className="stack">
            {clashes.map((c) => (
              <li key={`${c.date}${c.a}${c.b}`} className={`clash ${c.kind === "same_day" ? "bad" : "warn"}`}>
                <TriangleAlert aria-hidden="true" />
                <div>
                  <b>{CLASH[c.kind]}</b>
                  <p>
                    {c.a} ও {c.b}, {formatDayBn(c.date).full}
                    {c.kind === "next_day" && " থেকে"}
                  </p>
                </div>
              </li>
            ))}
          </ul>
        </Section>
      )}

      <Section title="আমার রুটিন" link={saved.length > 0 ? { href: "/universities", label: "আরও যোগ করো" } : undefined}>
        {saved.length > 0 || dates.length > 0 ? (
          <>
            <div className="mb-3 flex flex-wrap gap-2">
              <button type="button" className="btn" disabled={dates.length === 0} onClick={() => downloadIcs(dates, "admission-plan.ics")}>
                <CalendarPlus aria-hidden="true" />
                ফোনের ক্যালেন্ডারে নাও
              </button>
              {exams.length > 0 && <ShareCard exams={exams} site={site} />}
            </div>
            {unpicked && (
              <p className="muted mb-3">সব ইউনিটের পরীক্ষা দেখাচ্ছে। শুধু নিজেরগুলো রাখতে ভার্সিটির নামে চেপে ইউনিট বাছাই করো।</p>
            )}
            <ul className="tickets">
              {cards.map((c) => (
                <MyUniCard key={c.uni.slug} card={c} notice={notices[c.uni.slug]} today={today} />
              ))}
            </ul>
          </>
        ) : (
          <div className="empty">
            <strong>রুটিন এখনো খালি</strong>
            <p>ভার্সিটির তারায় চাপলে তার সব তারিখ এখানে সাজানো থাকবে।</p>
            <Link href="/universities" className="btn btn-primary mt-3">
              ভার্সিটি বাছাই করো
            </Link>
          </div>
        )}
      </Section>

      {saved.length > 0 && <Fees unis={saved} />}

      <Deadlines today={today} />

      <Section title="আমার তথ্য">
        <p className="mb-3">জিপিএ, সেভ করা তালিকা, ডেডলাইন আর সিলেবাস এই ব্রাউজার ছাড়া আর কোথাও নেই। মুছলে ফেরত আনা যাবে না।</p>
        <WipeButton />
      </Section>
    </>
  );
}
