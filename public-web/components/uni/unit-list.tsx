"use client";

import Link from "next/link";
import { pickedUnits, type Uni } from "@/lib/catalog";
import { formatTimeBn, rangeBn } from "@/lib/dates";
import { evaluateUnit, resultForCode, RESULT_LABELS, ruleText, type Result } from "@/lib/eligibility";
import { profileOf } from "@/lib/plan";
import { useSaved } from "@/lib/use-saved";
import { Bubble } from "../bits";

/** Units with exam dates and the student's own result; saved universities also get unit checkboxes. */
export function UnitList({ uni, units }: { uni: Uni; units: { code: string; name: string }[] }) {
  const { plan, setUnits } = useSaved();
  const profile = profileOf(plan);
  const saved = plan.saved.includes(uni.slug);
  const picked = pickedUnits(uni, plan);
  const rules = uni.rules?.units ?? [];

  const flip = (code: string) =>
    setUnits(uni.slug, picked.includes(code) ? picked.filter((c) => c !== code) : [...picked, code]);

  const mark = (result: Result | null) =>
    result && result !== "unknown" ? (
      <span className="inline-flex shrink-0 items-center gap-2 font-semibold">
        <Bubble result={result} label={false} />
        {RESULT_LABELS[result]}
      </span>
    ) : null;

  return (
    <>
      {units.length > 0 && (
        <ul className="list card">
          {units.map((u) => {
            const exams = uni.exams.filter((e) => e.unitCode === u.code);
            const text = (
              <span className="list-main">
                <span className="list-title block">{u.name}</span>
                <span className="list-sub block">
                  {exams.length
                    ? exams.map((e) => [rangeBn(e.date, e.endDate ?? null), formatTimeBn(e.time)].filter(Boolean).join(", ")).join("; ")
                    : "সামনে পরীক্ষার তারিখ নেই"}
                </span>
              </span>
            );
            return (
              <li key={u.code} className="list-row">
                {saved ? (
                  <label className="list-main flex min-h-11 cursor-pointer items-center gap-3">
                    <input type="checkbox" className="check" checked={picked.includes(u.code)} onChange={() => flip(u.code)} />
                    {text}
                  </label>
                ) : (
                  text
                )}
                {mark(profile && resultForCode(uni.rules, u.code, profile, uni.secondTimeText))}
              </li>
            );
          })}
        </ul>
      )}
      {saved && units.length > 1 && (
        <p className="muted mt-2">যে ইউনিটে পরীক্ষা দেবে শুধু সেটায় টিক দাও। তোমার রুটিনে তখন শুধু সেগুলোই থাকবে।</p>
      )}

      {rules.length > 0 && (
        <>
          <h3 className="mb-2 mt-5 text-base font-semibold">Unit requirements</h3>
          <ul className="list card">
            {rules.map((r) => {
              const mine = profile && evaluateUnit(r, profile, uni.secondTimeText);
              return (
                <li key={r.label} className="list-row">
                  <span className="list-main">
                    <span className="list-title block">{r.label}</span>
                    <span className="list-sub block">{ruleText(r)}</span>
                    {(mine ? mine.why : r.condition) && <span className="block">{mine ? mine.why : r.condition}</span>}
                  </span>
                  {mark(mine && mine.result)}
                </li>
              );
            })}
          </ul>
          {!profile && (
            <p className="mt-2">
              <Link href="/plan" className="link link-row">
                জিপিএ দিয়ে দেখো তুমি যোগ্য কি না
              </Link>
            </p>
          )}
        </>
      )}
    </>
  );
}
