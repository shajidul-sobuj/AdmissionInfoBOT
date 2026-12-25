"use client";

import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { useSyllabus } from "@/lib/use-syllabus";

/** Topics the student types in, for anything the chapter lists do not have. */
export function OwnTopics() {
  const { items, add, toggle, remove } = useSyllabus();
  const [text, setText] = useState("");

  return (
    <>
      <ul>
        {items.map((i) => (
          <li key={i.id} className="flex items-center">
            <label className="flex min-h-11 min-w-0 flex-1 items-center gap-3">
              <input type="checkbox" checked={i.done} onChange={() => toggle(i.id)} className="check" />
              <span className={`min-w-0 break-words ${i.done ? "text-muted line-through" : ""}`}>{i.text}</span>
            </label>
            <button type="button" onClick={() => remove(i.id)} aria-label={`${i.text} delete`} className="icon-btn">
              <Trash2 aria-hidden="true" />
            </button>
          </li>
        ))}
      </ul>
      <form
        className="my-2 flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          add(text);
          setText("");
        }}
      >
        <label htmlFor="syllabus-new" className="sr-only">
          New topic
        </label>
        <input
          id="syllabus-new"
          type="text"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="যেমন সাধারণ জ্ঞান, সংবিধান"
          className="input min-w-0 flex-1"
        />
        <button type="submit" className="btn">
          <Plus aria-hidden="true" />
          Add
        </button>
      </form>
    </>
  );
}
