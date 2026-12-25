"use client";

import { useState } from "react";
import { Calculator } from "lucide-react";
import { bnDigits } from "@/lib/dates";
import { meritScore } from "@/lib/merit";
import { parseGpa, toAscii } from "@/lib/plan";
import { useSaved } from "@/lib/use-saved";
import { gpaText } from "../profile-form";
import { Field } from "./field";

/** "" -> null, non-negative number -> number, anything else -> undefined. */
function parseNonNegative(text: string): number | null | undefined {
  const t = toAscii(text).trim();
  if (t === "") return null;
  if (!/^\d+(\.\d+)?$/.test(t)) return undefined;
  return Number(t);
}

function gpaError(text: string): string | null {
  const p = parseGpa(text);
  if (p === undefined) return "১.০০ থেকে ৫.০০ এর মধ্যে লেখো, যেমন ৪.৮৩";
  if (p === null) return "জিপিএ লেখো";
  return null;
}

function numError(text: string, required: boolean): string | null {
  const p = parseNonNegative(text);
  if (p === undefined) return "০ বা তার বেশি একটা সংখ্যা লেখো";
  if (p === null && required) return "একটা সংখ্যা লেখো";
  return null;
}

function Form({ initialSsc, initialHsc }: { initialSsc: string; initialHsc: string }) {
  const [ssc, setSsc] = useState(initialSsc);
  const [hsc, setHsc] = useState(initialHsc);
  const [sscW, setSscW] = useState("");
  const [hscW, setHscW] = useState("");
  const [exam, setExam] = useState("");
  const [submitted, setSubmitted] = useState(false);
  const [result, setResult] = useState<number | null>(null);

  const errors = [
    gpaError(ssc),
    gpaError(hsc),
    numError(sscW, true),
    numError(hscW, true),
    numError(exam, false),
  ];

  function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitted(true);
    if (errors.some((x) => x !== null)) {
      setResult(null);
      return;
    }
    setResult(
      meritScore({
        ssc: parseGpa(ssc) as number,
        hsc: parseGpa(hsc) as number,
        sscWeight: parseNonNegative(sscW) as number,
        hscWeight: parseNonNegative(hscW) as number,
        exam: parseNonNegative(exam) ?? null,
      }),
    );
  }

  return (
    <form onSubmit={onSubmit} noValidate className="mt-3">
      <div className="grid grid-cols-2 gap-3">
        <Field label="SSC জিপিএ" value={ssc} onChange={setSsc} error={errors[0]} submitted={submitted} placeholder="যেমন ৫.০০" />
        <Field label="HSC জিপিএ" value={hsc} onChange={setHsc} error={errors[1]} submitted={submitted} placeholder="যেমন ৪.৮৩" />
        <Field label="SSC-র গুণক" value={sscW} onChange={setSscW} error={errors[2]} submitted={submitted} placeholder="যেমন ৫" />
        <Field label="HSC-র গুণক" value={hscW} onChange={setHscW} error={errors[3]} submitted={submitted} placeholder="যেমন ৭.৫" />
      </div>
      <div className="mt-3">
        <Field
          label="ভর্তি পরীক্ষার নম্বর (থাকলে)"
          value={exam}
          onChange={setExam}
          error={errors[4]}
          submitted={submitted}
          hint="ফাঁকা রাখলে ০ ধরা হবে"
        />
      </div>
      <button
        type="submit"
        className="btn btn-primary mt-4"
      >
        <Calculator size={20} aria-hidden="true" />
        হিসাব করো
      </button>
      <div role="status" className="mt-3">
        {result !== null && (
          <p>
            মোট স্কোর: <span className="text-2xl font-bold">{bnDigits(result)}</span>
          </p>
        )}
      </div>
    </form>
  );
}

export function MeritHelper() {
  const { plan, ready } = useSaved();
  return (
    <section className="card card-pad" aria-labelledby="merit-h">
      <h2 id="merit-h" className="text-lg font-semibold">
        নিজে গুণক দিয়ে হিসাব
      </h2>
      <p className="muted">ভার্সিটির বিজ্ঞপ্তিতে জিপিএকে কত দিয়ে গুণ করতে বলেছে, সেটা বসাও।</p>
      <p className="muted">স্কোর = SSC × গুণক + HSC × গুণক + পরীক্ষার নম্বর</p>
      {/* Remount once the saved plan is readable so the GPA fields prefill. */}
      <Form
        key={ready ? "ready" : "loading"}
        initialSsc={gpaText(plan.ssc)}
        initialHsc={gpaText(plan.hsc)}
      />
    </section>
  );
}
