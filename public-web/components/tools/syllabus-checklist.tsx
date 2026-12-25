"use client";

import Link from "next/link";
import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { examTitle, myExams, type Uni } from "@/lib/catalog";
import { bnDigits } from "@/lib/dates";
import { studyPace } from "@/lib/syllabus";
import { useSaved } from "@/lib/use-saved";
import { useSyllabus } from "@/lib/use-syllabus";

/** How fast to go to finish before the student's next exam. */
function Pace({ unis, today, left }: { unis: Uni[]; today: string; left: number }) {
  const { plan } = useSaved();
  const next = myExams(unis, plan).find((e) => e.date > today);
  const pace = next && studyPace(left, next.date, today);
  if (!next)
    return (
      <p className="muted mt-3">
        {plan.saved.length > 0
          ? "তোমার সেভ করা ভার্সিটির সামনের পরীক্ষার তারিখ এখনো জানা নেই। এলে এখানে দেখাবে দিনে কতটুকু পড়তে হবে।"
          : "ভার্সিটি সেভ করলে এখানে দেখাবে পরীক্ষার আগে শেষ করতে দিনে কতটুকু পড়তে হবে।"}{" "}
        <Link href="/universities" className="link">
          {plan.saved.length > 0 ? "Add more" : "Choose universities"}
        </Link>
      </p>
    );
  if (!pace) return null;
  return (
    <p className="mt-3">
      {examTitle(next)} পরীক্ষার {bnDigits(pace.days)} দিন বাকি। আগে শেষ করতে{" "}
      <b>{pace.every ? `প্রতি ${bnDigits(pace.every)} দিনে একটা` : `দিনে ${bnDigits(pace.perDay!)}টা`}</b> করে পড়তে হবে।
    </p>
  );
}

export function SyllabusChecklist({ unis, today }: { unis: Uni[]; today: string }) {
  const { items, ready, add, toggle, remove } = useSyllabus();
  const [text, setText] = useState("");
  const done = items.filter((i) => i.done).length;

  return (
    <section className="card card-pad" aria-label="Syllabus checklist">
      <form
        className="mt-3 flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          add(text);
          setText("");
        }}
      >
        <label htmlFor="syllabus-new" className="sr-only">
          নতুন বিষয় বা অধ্যায়
        </label>
        <input
          id="syllabus-new"
          type="text"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="যেমন পদার্থবিজ্ঞান, ভেক্টর"
          className="input min-w-0 flex-1"
        />
        <button
          type="submit"
          className="btn btn-primary"
        >
          <Plus size={20} aria-hidden="true" />
          Add
        </button>
      </form>
      {!ready ? (
        <p className="mt-3 text-muted">Loading…</p>
      ) : items.length === 0 ? (
        <p className="mt-3 text-muted">এখনো কিছু যোগ করা হয়নি।</p>
      ) : (
        <>
          <p className="mt-3 text-sm text-muted">
            {bnDigits(done)}/{bnDigits(items.length)} done
          </p>
          <Pace unis={unis} today={today} left={items.length - done} />
          <ul>
            {items.map((i) => (
              <li key={i.id} className="flex items-center border-b border-rule">
                <label className="flex min-h-11 min-w-0 flex-1 items-center gap-3">
                  <input
                    type="checkbox"
                    checked={i.done}
                    onChange={() => toggle(i.id)}
                    className="check"
                  />
                  <span className={`break-words ${i.done ? "text-muted line-through" : ""}`}>{i.text}</span>
                </label>
                <button
                  type="button"
                  onClick={() => remove(i.id)}
                  aria-label={`${i.text} delete`}
                  className="inline-flex size-11 shrink-0 items-center justify-center text-muted hover:text-danger"
                >
                  <Trash2 size={20} aria-hidden="true" />
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
