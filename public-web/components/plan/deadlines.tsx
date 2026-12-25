"use client";

import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { formatDayBn } from "@/lib/dates";
import { cleanDeadline } from "@/lib/plan";
import { showToast } from "@/lib/toast";
import { safeExternalUrl } from "@/lib/timeline";
import { useSaved } from "@/lib/use-saved";
import { Ext, Section } from "../bits";
import { Field } from "../tools/field";

const EMPTY = { title: "", date: "", url: "" };

export function Deadlines({ today }: { today: string }) {
  const { plan, addDeadline, removeDeadline } = useSaved();
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState<string | null>(null);
  const items = [...plan.deadlines].sort((a, b) => a.date.localeCompare(b.date));
  const set = (key: keyof typeof EMPTY) => (v: string) => setForm({ ...form, [key]: v });

  function submit(e: React.FormEvent) {
    e.preventDefault();
    const d = cleanDeadline(form);
    if ("error" in d) return setError(d.error);
    addDeadline(d);
    showToast("ডেডলাইন যোগ হয়েছে");
    setForm(EMPTY);
    setError(null);
  }

  return (
    <Section title="My deadlines" id="deadlines">
      {items.length > 0 && (
        <ul className="list card mb-3">
          {items.map((d) => {
            const href = safeExternalUrl(d.url);
            return (
              <li key={d.id} className="list-row">
                <div className="list-main">
                  <p className="list-title break-words">{d.title}</p>
                  <p className="list-sub">
                    {formatDayBn(d.date).full}
                    {d.date < today && ", পেরিয়ে গেছে"}
                  </p>
                  {href && <Ext href={href}>Open link</Ext>}
                </div>
                <button type="button" className="icon-btn" onClick={() => {
                    removeDeadline(d.id);
                    showToast("ডেডলাইন মুছে ফেলা হয়েছে", { label: "Undo", run: () => addDeadline(d) });
                  }} aria-label={`${d.title} delete`}>
                  <Trash2 aria-hidden="true" />
                </button>
              </li>
            );
          })}
        </ul>
      )}
      <form onSubmit={submit} noValidate className="card card-pad stack">
        <div className="form-grid">
          <Field label="Title" value={form.title} onChange={set("title")} error={null} submitted={false} inputMode="text" placeholder="যেমন কুয়েটের টাকা জমা" />
          <Field label="Date" type="date" value={form.date} onChange={set("date")} error={null} submitted={false} />
          <Field label="Link (optional)" type="url" inputMode="url" value={form.url} onChange={set("url")} error={null} submitted={false} placeholder="https://" />
        </div>
        <p role="alert" className="field-error">
          {error}
        </p>
        <div>
          <button type="submit" className="btn btn-primary">
            <Plus aria-hidden="true" />
            Add
          </button>
        </div>
      </form>
    </Section>
  );
}
