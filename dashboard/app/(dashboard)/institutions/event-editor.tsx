"use client";

import { CheckCircle2, Pencil, Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Badge, verificationTone } from "@/components/status-badge";
import type { TimelineEventRow, UnitRow } from "@/lib/db-types";
import { EVENT_TYPE_LABELS, formatDateBn, VERIFICATION_LABELS } from "@/lib/format";
import { createClient } from "@/lib/supabase/client";
import {
  approvePayload,
  buildEventRow,
  dbErrorMessage,
  emptyEventForm,
  eventToForm,
  type EventForm,
} from "@/lib/timeline-form";
import { buttonClass, iconButtonClass, inputClass, primaryClass } from "./unit-editor";

type NoticeOption = { id: number; title: string | null; published_at: string | null };

const labelClass = "text-xs font-medium text-zinc-700 dark:text-zinc-300";

export function EventEditor({
  cycleId,
  institutionId,
  units,
  events,
}: {
  cycleId: number;
  institutionId: number;
  units: UnitRow[];
  events: TimelineEventRow[];
}) {
  const router = useRouter();
  const [editingId, setEditingId] = useState<number | "new" | null>(null);
  const [form, setForm] = useState<EventForm>(emptyEventForm());
  const [notices, setNotices] = useState<NoticeOption[] | null>(null);
  const [noticeError, setNoticeError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const unitMap = new Map(units.map((u) => [u.id, u]));

  async function loadNotices() {
    if (notices !== null) return;
    const { data, error: dbError } = await createClient()
      .from("documents")
      .select("id,title,published_at")
      .eq("institution_id", institutionId)
      .order("published_at", { ascending: false, nullsFirst: false })
      .limit(30);
    if (dbError) {
      setNotices([]);
      setNoticeError(`নোটিশ আনা যায়নি: ${dbError.message}`);
      return;
    }
    setNotices((data ?? []) as NoticeOption[]);
  }

  function open(target: number | "new", initial: EventForm) {
    setError(null);
    setEditingId(target);
    setForm(initial);
    void loadNotices();
  }

  async function save(e: FormEvent) {
    e.preventDefault();
    if (editingId === null) return;
    const built = buildEventRow(form, cycleId, new Date());
    if (!built.ok) {
      setError(built.error);
      return;
    }
    setBusy(true);
    setError(null);
    const supabase = createClient();
    const { error: dbError } =
      editingId === "new"
        ? await supabase.from("timeline_events").insert(built.row)
        : await supabase.from("timeline_events").update(built.row).eq("id", editingId);
    setBusy(false);
    if (dbError) {
      setError(dbErrorMessage(dbError, "event"));
      return;
    }
    setEditingId(null);
    router.refresh();
  }

  async function run(action: () => PromiseLike<{ error: { code?: string; message: string } | null }>) {
    setBusy(true);
    setError(null);
    const { error: dbError } = await action();
    setBusy(false);
    if (dbError) {
      setError(dbErrorMessage(dbError, "event"));
      return;
    }
    router.refresh();
  }

  function remove(ev: TimelineEventRow) {
    if (!window.confirm("এই ইভেন্ট মুছবেন? পাবলিক সাইট থেকেও সরে যাবে।")) return;
    void run(() => createClient().from("timeline_events").delete().eq("id", ev.id));
  }

  function approve(ev: TimelineEventRow) {
    void run(() => createClient().from("timeline_events").update(approvePayload(new Date())).eq("id", ev.id));
  }

  const set = (key: keyof EventForm) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  return (
    <div>
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs font-semibold text-zinc-700 dark:text-zinc-300">টাইমলাইন ইভেন্ট</p>
        <button
          type="button"
          disabled={busy}
          onClick={() => open("new", emptyEventForm())}
          className={buttonClass}
        >
          <Plus className="size-3.5" aria-hidden /> ইভেন্ট যোগ করুন
        </button>
      </div>

      {editingId !== null && (
        <form
          onSubmit={save}
          className="mt-2 grid gap-3 rounded-lg border border-zinc-200 bg-white p-3 sm:grid-cols-2 dark:border-zinc-800 dark:bg-zinc-900"
        >
          <label className={labelClass}>
            ধরন
            <select value={form.event_type} onChange={set("event_type")} className={inputClass}>
              {Object.entries(EVENT_TYPE_LABELS).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label className={labelClass}>
            ইউনিট
            <select value={form.unit_id} onChange={set("unit_id")} className={inputClass}>
              <option value="">সব ইউনিট</option>
              {units.map((u) => (
                <option key={u.id} value={String(u.id)}>
                  {u.code}
                  {u.name_bn ? ` — ${u.name_bn}` : ""}
                </option>
              ))}
            </select>
          </label>
          <label className={labelClass}>
            তারিখ
            <input type="date" required value={form.date} onChange={set("date")} className={inputClass} />
          </label>
          <label className={labelClass}>
            শেষ তারিখ (ঐচ্ছিক, যেমন আবেদনের সময়সীমা)
            <input type="date" value={form.end_date} onChange={set("end_date")} className={inputClass} />
          </label>
          <label className={labelClass}>
            সময় (ঐচ্ছিক)
            <input value={form.time_text} onChange={set("time_text")} placeholder="সকাল ১০টা" className={inputClass} />
          </label>
          <label className={labelClass}>
            সংক্ষিপ্ত বিবরণ (ঐচ্ছিক)
            <input
              maxLength={200}
              value={form.display_bn}
              onChange={set("display_bn")}
              placeholder="A ইউনিটের ভর্তি পরীক্ষা"
              className={inputClass}
            />
          </label>
          <label className={`${labelClass} sm:col-span-2`}>
            অফিসিয়াল নোটিশ (সূত্র)
            <select value={form.document_id} onChange={set("document_id")} className={inputClass}>
              <option value="">{notices === null ? "নোটিশ আনা হচ্ছে…" : "নোটিশ নেই"}</option>
              {(notices ?? []).map((n) => (
                <option key={n.id} value={String(n.id)}>
                  #{n.id} · {(n.title ?? "").slice(0, 60)}
                  {n.published_at ? ` · ${formatDateBn(n.published_at)}` : ""}
                </option>
              ))}
            </select>
            {noticeError && <span className="mt-1 block text-red-700 dark:text-red-400">{noticeError}</span>}
          </label>
          <div className="flex gap-2 sm:col-span-2">
            <button type="submit" disabled={busy} className={primaryClass}>
              {busy ? "সংরক্ষণ হচ্ছে…" : "সংরক্ষণ"}
            </button>
            <button type="button" disabled={busy} onClick={() => setEditingId(null)} className={buttonClass}>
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

      {events.length === 0 ? (
        <p className="mt-1 text-xs text-zinc-500">কোনো ইভেন্ট নেই।</p>
      ) : (
        <div className="mt-1.5 overflow-x-auto rounded-lg border border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900">
          <table className="min-w-full divide-y divide-zinc-200 text-left text-xs dark:divide-zinc-800">
            <thead className="bg-zinc-50 text-[11px] text-zinc-500 dark:bg-zinc-950">
              <tr>
                <th className="px-3 py-2">ধরন</th>
                <th className="px-3 py-2">ইউনিট</th>
                <th className="px-3 py-2">তারিখ</th>
                <th className="px-3 py-2">বিবরণ</th>
                <th className="px-3 py-2">যাচাই</th>
                <th className="px-3 py-2">
                  <span className="sr-only">কাজ</span>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800">
              {events.map((ev) => {
                const unit = ev.unit_id ? unitMap.get(ev.unit_id) : null;
                const label = EVENT_TYPE_LABELS[ev.event_type] ?? ev.event_type;
                return (
                  <tr key={ev.id}>
                    <td className="whitespace-nowrap px-3 py-2 font-medium">{label}</td>
                    <td className="whitespace-nowrap px-3 py-2 font-mono">{unit ? unit.code : "সব"}</td>
                    <td className="whitespace-nowrap px-3 py-2">
                      {formatDateBn(ev.date)}
                      {ev.end_date ? ` → ${formatDateBn(ev.end_date)}` : ""}
                      {ev.time_text ? ` (${ev.time_text})` : ""}
                    </td>
                    <td className="max-w-xs px-3 py-2">
                      <span>{ev.display_bn ?? "—"}</span>
                      {ev.document_id && (
                        <Link
                          href={`/documents/${ev.document_id}`}
                          className="ml-2 text-sky-700 underline dark:text-sky-400"
                        >
                          ডক #{ev.document_id}
                        </Link>
                      )}
                    </td>
                    <td className="whitespace-nowrap px-3 py-2">
                      <Badge tone={verificationTone(ev.verification)}>
                        {VERIFICATION_LABELS[ev.verification] ?? ev.verification}
                      </Badge>
                    </td>
                    <td className="whitespace-nowrap px-1 py-1">
                      <div className="flex items-center justify-end">
                        {ev.verification === "unverified" && ev.date && (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => approve(ev)}
                            className={`${buttonClass} mr-1`}
                          >
                            <CheckCircle2 className="size-3.5" aria-hidden /> অনুমোদন দিন
                          </button>
                        )}
                        <button
                          type="button"
                          disabled={busy}
                          aria-label={`${label} সম্পাদনা`}
                          onClick={() => open(ev.id, eventToForm(ev))}
                          className={iconButtonClass}
                        >
                          <Pencil className="size-3.5" aria-hidden />
                        </button>
                        <button
                          type="button"
                          disabled={busy}
                          aria-label={`${label} মুছুন`}
                          onClick={() => remove(ev)}
                          className={iconButtonClass}
                        >
                          <Trash2 className="size-3.5" aria-hidden />
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
