"use client";

import { useState } from "react";
import { Calculator } from "lucide-react";
import { bnDigits } from "@/lib/dates";
import { meritScore } from "@/lib/merit";
import { parseGpa } from "@/lib/plan";
import { useSaved } from "@/lib/use-saved";
import { gpaText } from "../profile-form";
import { Field } from "./field";
import { parseNonNegative } from "./number";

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
        <Field label="SSC GPA" value={ssc} onChange={setSsc} error={errors[0]} submitted={submitted} placeholder="যেমন ৫.০০" />
        <Field label="HSC GPA" value={hsc} onChange={setHsc} error={errors[1]} submitted={submitted} placeholder="যেমন ৪.৮৩" />
        <Field label="SSC multiplier" value={sscW} onChange={setSscW} error={errors[2]} submitted={submitted} placeholder="যেমন ৫" />
        <Field label="HSC multiplier" value={hscW} onChange={setHscW} error={errors[3]} submitted={submitted} placeholder="যেমন ৭.৫" />
      </div>
      <div className="mt-3">
        <Field
          label="Admission test mark (optional)"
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
        Calculate
      </button>
      <div role="status" className="mt-3">
        {result !== null && (
          <p>
            Total score: <span className="text-2xl font-bold">{bnDigits(result)}</span>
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
        Custom multiplier
      </h2>
      <p className="muted">ভার্সিটির বিজ্ঞপ্তিতে জিপিএকে কত দিয়ে গুণ করতে বলেছে, সেটা বসাও।</p>
      <p className="muted">Score = SSC × multiplier + HSC × multiplier + test mark</p>
      {/* Remount once the saved plan is readable so the GPA fields prefill. */}
      <Form
        key={ready ? "ready" : "loading"}
        initialSsc={gpaText(plan.ssc)}
        initialHsc={gpaText(plan.hsc)}
      />
    </section>
  );
}
