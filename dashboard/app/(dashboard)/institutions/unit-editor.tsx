"use client";

import { Pencil, Plus, Trash2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import type { TimelineEventRow, UnitRow } from "@/lib/db-types";
import { createClient } from "@/lib/supabase/client";
import { buildUnitRow, dbErrorMessage } from "@/lib/timeline-form";

export const inputClass =
  "mt-1 w-full rounded-lg border border-zinc-300 bg-white px-2.5 py-1.5 text-xs dark:border-zinc-700 dark:bg-zinc-900";
export const buttonClass =
  "inline-flex min-h-9 items-center gap-1 rounded-lg border border-zinc-300 bg-white px-2.5 py-1 text-xs font-medium text-zinc-800 hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:bg-zinc-800";
export const primaryClass =
  "inline-flex min-h-9 items-center rounded-lg bg-zinc-900 px-3 py-1 text-xs font-medium text-white hover:bg-zinc-700 disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-900";
export const iconButtonClass =
  "inline-flex size-9 items-center justify-center rounded-lg text-zinc-500 hover:bg-zinc-100 hover:text-zinc-900 disabled:opacity-50 dark:hover:bg-zinc-800 dark:hover:text-zinc-100";

type Editing = { id: number | null; code: string; name_bn: string };

export function UnitEditor({
  cycleId,
  units,
  events,
}: {
  cycleId: number;
  units: UnitRow[];
  events: TimelineEventRow[];
}) {
  const router = useRouter();
  const [editing, setEditing] = useState<Editing | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save(e: FormEvent) {
    e.preventDefault();
    if (!editing) return;
    const built = buildUnitRow(editing.code, editing.name_bn, cycleId, new Date());
    if (!built.ok) {
      setError(built.error);
      return;
    }
    setBusy(true);
    setError(null);
    const supabase = createClient();
    const { error: dbError } =
      editing.id === null
        ? await supabase.from("units").insert(built.row)
        : await supabase.from("units").update(built.row).eq("id", editing.id);
    setBusy(false);
    if (dbError) {
      setError(dbErrorMessage(dbError, "unit"));
      return;
    }
    setEditing(null);
    router.refresh();
  }

  async function remove(unit: UnitRow) {
    // The FK would null unit_id but leave unit_key stale, so refuse while events use the unit.
    const used = events.filter((ev) => ev.unit_id === unit.id).length;
    if (used > 0) {
      setError(`এই ইউনিটে ${used}টি ইভেন্ট আছে — আগে সেগুলো সরান বা অন্য ইউনিটে নিন।`);
      return;
    }
    if (!window.confirm(`ইউনিট ${unit.code} মুছবেন?`)) return;
    setBusy(true);
    setError(null);
    const { error: dbError } = await createClient().from("units").delete().eq("id", unit.id);
    setBusy(false);
    if (dbError) {
      setError(dbErrorMessage(dbError, "unit"));
      return;
    }
    router.refresh();
  }

  return (
    <div>
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs font-semibold text-zinc-700 dark:text-zinc-300">ইউনিটসমূহ</p>
        <button
          type="button"
          disabled={busy}
          onClick={() => {
            setError(null);
            setEditing({ id: null, code: "", name_bn: "" });
          }}
          className={buttonClass}
        >
          <Plus className="size-3.5" aria-hidden /> ইউনিট যোগ করুন
        </button>
      </div>

      {units.length === 0 ? (
        <p className="mt-1 text-xs text-zinc-500">কোনো ইউনিট নেই।</p>
      ) : (
        <div className="mt-1.5 flex flex-wrap gap-1.5">
          {units.map((u) => (
            <span
              key={u.id}
              className="inline-flex items-center rounded-lg border border-zinc-200 bg-white pl-2.5 text-xs dark:border-zinc-700 dark:bg-zinc-900"
            >
              <strong className="font-mono">{u.code}</strong>
              {u.name_bn ? <span className="ml-1">— {u.name_bn}</span> : null}
              <button
                type="button"
                disabled={busy}
                aria-label={`ইউনিট ${u.code} সম্পাদনা`}
                onClick={() => {
                  setError(null);
                  setEditing({ id: u.id, code: u.code, name_bn: u.name_bn ?? "" });
                }}
                className={iconButtonClass}
              >
                <Pencil className="size-3.5" aria-hidden />
              </button>
              <button
                type="button"
                disabled={busy}
                aria-label={`ইউনিট ${u.code} মুছুন`}
                onClick={() => remove(u)}
                className={iconButtonClass}
              >
                <Trash2 className="size-3.5" aria-hidden />
              </button>
            </span>
          ))}
        </div>
      )}

      {editing && (
        <form
          onSubmit={save}
          className="mt-2 grid gap-2 rounded-lg border border-zinc-200 bg-white p-3 sm:grid-cols-[8rem_1fr_auto] sm:items-end dark:border-zinc-800 dark:bg-zinc-900"
        >
          <label className="text-xs font-medium text-zinc-700 dark:text-zinc-300">
            কোড
            <input
              required
              maxLength={32}
              value={editing.code}
              onChange={(e) => setEditing({ ...editing, code: e.target.value })}
              placeholder="A"
              className={`${inputClass} font-mono`}
            />
          </label>
          <label className="text-xs font-medium text-zinc-700 dark:text-zinc-300">
            বাংলা নাম (ঐচ্ছিক)
            <input
              value={editing.name_bn}
              onChange={(e) => setEditing({ ...editing, name_bn: e.target.value })}
              placeholder="বিজ্ঞান"
              className={inputClass}
            />
          </label>
          <div className="flex gap-2">
            <button type="submit" disabled={busy} className={primaryClass}>
              {busy ? "সংরক্ষণ হচ্ছে…" : "সংরক্ষণ"}
            </button>
            <button type="button" disabled={busy} onClick={() => setEditing(null)} className={buttonClass}>
              বাতিল
            </button>
          </div>
        </form>
      )}

      {error && (
        <p role="alert" className="mt-1.5 text-xs text-red-700 dark:text-red-400">
          {error}
        </p>
      )}
    </div>
  );
}
