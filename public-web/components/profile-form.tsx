"use client";

import { useState } from "react";
import { bnDigits } from "@/lib/dates";
import { GROUPS, parseGpa, type Group, type PlanState } from "@/lib/plan";
import { useSaved } from "@/lib/use-saved";
import { Field } from "./tools/field";

export const GPA_ERROR = "১.০০ থেকে ৫.০০ এর মধ্যে লেখো, যেমন ৪.৮৩";
export const gpaText = (n: number | null) => (n === null ? "" : bnDigits(n.toFixed(2)));

type Props = { submitLabel: string; onSaved?: () => void };

/**
 * Group, both GPAs and the second-time switch. Nothing has a form name that could reach a URL:
 * the values go to the browser's own storage only. The button waits for hydration.
 */
function Form({ plan, ready, submitLabel, onSaved }: Props & { plan: PlanState; ready: boolean }) {
  const { setProfile } = useSaved();
  const [group, setGroup] = useState<Group | null>(plan.group);
  const [ssc, setSsc] = useState(gpaText(plan.ssc));
  const [hsc, setHsc] = useState(gpaText(plan.hsc));
  const [second, setSecond] = useState(plan.secondTime);
  const [submitted, setSubmitted] = useState(false);
  const error = (text: string) => (parseGpa(text) == null ? GPA_ERROR : null);

  function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSubmitted(true);
    const s = parseGpa(ssc);
    const h = parseGpa(hsc);
    if (!group || s == null || h == null) {
      const form = e.currentTarget;
      requestAnimationFrame(() =>
        form.querySelector<HTMLElement>(group ? '[aria-invalid="true"]' : 'input[type="radio"]')?.focus(),
      );
      return;
    }
    setProfile({ group, ssc: s, hsc: h, secondTime: second });
    onSaved?.();
  }

  return (
    <form onSubmit={submit} noValidate className="stack">
      <fieldset aria-describedby={submitted && !group ? "group-err" : undefined}>
        <legend className="font-semibold">HSC বিভাগ</legend>
        <div className="flex flex-wrap gap-x-3">
          {GROUPS.map((g) => (
            <label key={g.key} className="omr-pick">
              <input type="radio" name="group" checked={group === g.key} onChange={() => setGroup(g.key)} />
              {g.label}
            </label>
          ))}
        </div>
        {submitted && !group && (
          <p id="group-err" className="field-error">
            তোমার বিভাগ বাছাই করো
          </p>
        )}
      </fieldset>
      <div className="grid max-w-md grid-cols-2 gap-3">
        <Field label="SSC জিপিএ" value={ssc} onChange={setSsc} error={error(ssc)} submitted={submitted} placeholder="যেমন ৪.৮৩" />
        <Field label="HSC জিপিএ" value={hsc} onChange={setHsc} error={error(hsc)} submitted={submitted} placeholder="যেমন ৪.৫০" />
      </div>
      <label className="toggle min-h-11">
        <input type="checkbox" role="switch" checked={second} onChange={(e) => setSecond(e.target.checked)} />
        সেকেন্ড টাইমার (আগেও ভর্তি পরীক্ষার বছর গেছে)
      </label>
      <div>
        <button type="submit" disabled={!ready} className="btn btn-primary">
          {submitLabel}
        </button>
      </div>
    </form>
  );
}

export function ProfileForm(props: Props) {
  const { plan, ready } = useSaved();
  // Remounts once the stored plan is readable, and after "delete my data".
  const key = `${ready}${plan.group}${plan.ssc}${plan.hsc}${plan.secondTime}`;
  return <Form key={key} plan={plan} ready={ready} {...props} />;
}
