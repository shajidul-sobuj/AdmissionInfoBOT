"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { CalendarPlus, TriangleAlert } from "lucide-react";
import { downloadIcs } from "@/lib/calendar-file";
import { dateNote, examTitle, pickedUnits, myDates, myExams, type Uni } from "@/lib/catalog";
import { bnDigits, formatDayBn } from "@/lib/dates";
import { findClashes, parseFeeTaka } from "@/lib/plan";
import { useSaved } from "@/lib/use-saved";
import { Loading, Logo, Section, Ticket } from "../bits";
import { ProfileForm } from "../profile-form";
import { SaveButton } from "../save-button";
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

export function PlanView({ unis, today, site }: { unis: Uni[]; today: string; site: string }) {
  const { plan, ready } = useSaved();
  const [note, setNote] = useState("");
  const status = useRef<HTMLParagraphElement>(null);
  const saved = plan.saved.flatMap((slug) => unis.find((u) => u.slug === slug) ?? []);
  const dates = myDates(unis, plan, today);
  const exams = myExams(unis, plan);
  const clashes = findClashes(exams.map((e) => ({ slug: e.slug, date: e.date, endDate: e.endDate, label: examTitle(e) })));

  if (!ready) return <Loading />;
  return (
    <>
      <div className="card card-pad">
        <h2 className="mb-2 text-lg font-semibold">আমার জিপিএ</h2>
        <ProfileForm submitLabel="সেভ করো" onSaved={() => {
            setNote("সেভ হয়েছে");
            setTimeout(() => status.current?.focus());
          }} />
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

      <Section title="আমার রুটিন">
        {dates.length > 0 ? (
          <>
            <div className="mb-3 flex flex-wrap gap-2">
              <button type="button" className="btn" onClick={() => downloadIcs(dates, "admission-plan.ics")}>
                <CalendarPlus aria-hidden="true" />
                ফোনের ক্যালেন্ডারে নাও
              </button>
              {exams.length > 0 && <ShareCard exams={exams} site={site} />}
            </div>
            <div className="tickets">
              {dates.map((d) => (
                <Ticket
                  key={d.key}
                  href={d.slug ? `/u/${d.slug}` : "#deadlines"}
                  iso={d.when}
                  title={d.title}
                  meta={
                    <>
                      <span>{dateNote(d)}</span>
                      {!d.slug && <span>নিজের ডেডলাইন</span>}
                    </>
                  }
                  saved
                />
              ))}
            </div>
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

      {saved.length > 0 && (
        <Section title="সেভ করা ভার্সিটি" link={{ href: "/universities", label: "আরও যোগ করো" }}>
          <ul className="list card">
            {saved.map((u) => {
              const picked = pickedUnits(u, plan).length;
              return (
                <li key={u.slug} className="list-row">
                  <Logo src={u.logo} name={u.short ?? u.name} />
                  <div className="list-main">
                    <Link href={`/u/${u.slug}`} className="list-title hover:underline">
                      {u.name}
                    </Link>
                    <p className="list-sub">{picked ? `${bnDigits(picked)}টি ইউনিট বাছাই করা` : "সব ইউনিট, ভার্সিটির পেজে বাছাই করতে পারো"}</p>
                  </div>
                  <SaveButton slug={u.slug} name={u.short ?? u.name} />
                </li>
              );
            })}
          </ul>
        </Section>
      )}

      {saved.length > 0 && <Fees unis={saved} />}

      <Deadlines today={today} />

      <Section title="আমার তথ্য">
        <p className="mb-3">জিপিএ, সেভ করা তালিকা, ডেডলাইন আর সিলেবাস এই ব্রাউজার ছাড়া আর কোথাও নেই। মুছলে ফেরত আনা যাবে না।</p>
        <WipeButton />
      </Section>
    </>
  );
}
