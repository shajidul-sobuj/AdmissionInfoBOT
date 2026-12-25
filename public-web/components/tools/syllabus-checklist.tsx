"use client";

import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { bnDigits } from "@/lib/dates";
import { useSyllabus } from "@/lib/use-syllabus";

export function SyllabusChecklist() {
  const { items, ready, add, toggle, remove } = useSyllabus();
  const [text, setText] = useState("");
  const done = items.filter((i) => i.done).length;

  return (
    <section id="syllabus" className="card card-pad" aria-labelledby="syllabus-h">
      <h2 id="syllabus-h" className="text-lg font-semibold">
        সিলেবাস চেকলিস্ট
      </h2>
      <p className="muted">যা পড়া শেষ হলো টিক দাও। শুধু এই ব্রাউজারে থাকে।</p>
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
          যোগ করো
        </button>
      </form>
      {!ready ? (
        <p className="mt-3 text-muted">লোড হচ্ছে…</p>
      ) : items.length === 0 ? (
        <p className="mt-3 text-muted">এখনো কিছু যোগ করা হয়নি।</p>
      ) : (
        <>
          <p className="mt-3 text-sm text-muted">
            {bnDigits(done)}/{bnDigits(items.length)} সম্পন্ন
          </p>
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
                  aria-label={`${i.text} মুছে ফেলো`}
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
