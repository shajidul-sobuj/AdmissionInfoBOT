"use client";

import { useState } from "react";
import { bnDigits } from "@/lib/dates";
import { markAfterCuts } from "@/lib/merit";
import { Unchecked } from "../bits";
import { Field } from "./field";
import { parseNonNegative } from "./number";

const count = (text: string) => {
  const n = parseNonNegative(text);
  return n === undefined || (n !== null && !Number.isInteger(n)) ? "পূর্ণ সংখ্যা লেখো, যেমন ৪০" : null;
};
const mark = (text: string) => (parseNonNegative(text) == null ? "০ বা তার বেশি একটা সংখ্যা লেখো" : null);

export function MarkCalculator({ rules }: { rules: { slug: string; name: string; text: string; unchecked: boolean }[] }) {
  const [right, setRight] = useState("");
  const [wrong, setWrong] = useState("");
  const [each, setEach] = useState("১");
  const [cut, setCut] = useState("০.২৫");
  const [slug, setSlug] = useState("");
  const rule = rules.find((r) => r.slug === slug);
  const bad = [count(right), count(wrong), mark(each), mark(cut)].some(Boolean);
  const r = parseNonNegative(right) ?? 0;
  const w = parseNonNegative(wrong) ?? 0;
  const lost = markAfterCuts({ right: 0, wrong: w, each: 0, cut: parseNonNegative(cut) ?? 0 });
  const total = markAfterCuts({ right: r, wrong: w, each: parseNonNegative(each) ?? 0, cut: parseNonNegative(cut) ?? 0 });
  const show = !bad && (right.trim() !== "" || wrong.trim() !== "");

  return (
    <section className="card card-pad" aria-label="Negative marking calculator">
      {rules.length > 0 && (
        <div className="field mb-4">
          <label htmlFor="nm-uni">University rule (optional)</label>
          <select id="nm-uni" value={slug} onChange={(e) => setSlug(e.target.value)}>
            <option value="">Select</option>
            {rules.map((x) => (
              <option key={x.slug} value={x.slug}>
                {x.name}
              </option>
            ))}
          </select>
          <p role="status" className="muted">
            {rule && `${rule.unchecked ? "নিয়ম" : "বিজ্ঞপ্তিতে লেখা"}: ${rule.text}। নিচের ঘরে সেই মতো বসাও।`}
            {rule?.unchecked && <Unchecked />}
          </p>
        </div>
      )}
      <div className="form-grid">
        <Field label="Right answers" value={right} onChange={setRight} error={count(right)} submitted={false} inputMode="numeric" placeholder="যেমন ৬০" />
        <Field label="Wrong answers" value={wrong} onChange={setWrong} error={count(wrong)} submitted={false} inputMode="numeric" placeholder="যেমন ১২" />
        <Field label="Mark per question" value={each} onChange={setEach} error={mark(each)} submitted />
        <Field label="Cut per wrong answer" value={cut} onChange={setCut} error={mark(cut)} submitted />
      </div>
      <div role="status" className="mt-4">
        {show ? (
          <>
            <p>
              Your mark: <span className="text-2xl font-bold">{bnDigits(total)}</span>
            </p>
            <p className="muted">ভুলের জন্য কাটা গেছে {bnDigits(Math.abs(lost))}</p>
          </>
        ) : (
          <p className="muted">কয়টা ঠিক আর কয়টা ভুল, লিখলেই নম্বর দেখাবে।</p>
        )}
      </div>
    </section>
  );
}
