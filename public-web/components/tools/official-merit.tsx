"use client";

import { useState } from "react";
import { bnDigits } from "@/lib/dates";
import { officialMerit, type Merit } from "@/lib/eligibility";
import { parseGpa, toAscii } from "@/lib/plan";
import { useSaved } from "@/lib/use-saved";
import { Ext, Unchecked } from "../bits";
import { GPA_ERROR, gpaText } from "../profile-form";
import { Field } from "./field";

type Item = { slug: string; name: string; merit: Merit; secondTime: string | null; unchecked: boolean; site: string | null };

function Form({ items, initialSsc, initialHsc }: { items: Item[]; initialSsc: string; initialHsc: string }) {
  const [slug, setSlug] = useState(items[0].slug);
  const [ssc, setSsc] = useState(initialSsc);
  const [hsc, setHsc] = useState(initialHsc);
  const [exam, setExam] = useState("");
  const item = items.find((i) => i.slug === slug)!;
  const { merit } = item;
  const s = parseGpa(ssc);
  const h = parseGpa(hsc);
  const examText = toAscii(exam).trim();
  const mark = examText === "" ? 0 : /^\d+(\.\d+)?$/.test(examText) && Number(examText) <= merit.exam_max ? Number(examText) : null;
  const out = s != null && h != null && mark !== null ? officialMerit(merit, s, h, mark) : null;

  return (
    <>
      <div className="form-grid mt-3">
        <div className="field">
          <label htmlFor="om-uni">University</label>
          <select id="om-uni" value={slug} onChange={(e) => setSlug(e.target.value)}>
            {items.map((i) => (
              <option key={i.slug} value={i.slug}>
                {i.name}
              </option>
            ))}
          </select>
        </div>
        <Field label="SSC GPA" value={ssc} onChange={setSsc} error={s == null ? GPA_ERROR : null} submitted={false} placeholder="যেমন ৫.০০" />
        <Field label="HSC GPA" value={hsc} onChange={setHsc} error={h == null ? GPA_ERROR : null} submitted={false} placeholder="যেমন ৪.৮৩" />
        <Field
          label={`Test mark (out of ${bnDigits(merit.exam_max)})`}
          value={exam}
          onChange={setExam}
          error={mark === null ? `০ থেকে ${bnDigits(merit.exam_max)} এর মধ্যে লেখো` : null}
          submitted={false}
        />
      </div>
      <p className="muted mt-3">
        Formula: SSC × {bnDigits(merit.ssc)} + HSC × {bnDigits(merit.hsc)} + test mark
      </p>
      {item.unchecked && <Unchecked />}
      <div role="status" className="score-out mt-2">
        {out && (
          <>
            <p className="score-box">
              From GPA
              <span className="big block">
                {bnDigits(out.gpa)} / {bnDigits(out.gpaMax)}
              </span>
            </p>
            <p className="score-box">
              {examText ? "Total" : "Total (without test mark)"}
              <span className="big block">
                {bnDigits(out.total)} / {bnDigits(out.max)}
              </span>
            </p>
          </>
        )}
      </div>
      {item.secondTime && <p className="mt-2">সেকেন্ড টাইম: {item.secondTime}। এই হিসাবে সেটা কাটা হয়নি।</p>}
      {item.site && <Ext href={item.site}>Check official site</Ext>}
    </>
  );
}

/** Merit score by the formula in the university's own notice. */
export function OfficialMerit({ items }: { items: Item[] }) {
  const { plan, ready } = useSaved();
  return (
    <section className="card card-pad" aria-labelledby="official-h">
      <h2 id="official-h" className="text-lg font-semibold">
        Official merit score
      </h2>
      <p className="muted">যাদের বিজ্ঞপ্তিতে হিসাবটা লেখা আছে শুধু তারাই তালিকায়।</p>
      <Form key={String(ready)} items={items} initialSsc={gpaText(plan.ssc)} initialHsc={gpaText(plan.hsc)} />
    </section>
  );
}
