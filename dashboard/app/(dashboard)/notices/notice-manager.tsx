"use client";

import { Pencil, Plus, Trash2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useRef, useState, type ChangeEvent, type FormEvent } from "react";
import { Badge } from "@/components/status-badge";
import {
  appDbError,
  buildNotice,
  emptyNoticeForm,
  IMAGE_BUCKET,
  IMAGE_MAX_BYTES,
  IMAGE_TYPES,
  KIND_LABELS,
  noticeStatus,
  noticeToForm,
  PLACE_LABELS,
  type NoticeForm,
  type NoticeRow,
} from "@/lib/app-control";
import { formatDateTimeBn } from "@/lib/format";
import { createClient } from "@/lib/supabase/client";
import { buttonClass, iconButtonClass, inputClass, primaryClass } from "../institutions/unit-editor";

const labelClass = "text-xs font-medium text-zinc-700 dark:text-zinc-300";
const STATUS = {
  live: ["success", "এখন দেখাচ্ছে"],
  scheduled: ["info", "সময় হলে দেখাবে"],
  ended: ["neutral", "সময় শেষ"],
  off: ["warning", "বন্ধ"],
} as const;

/** `now` comes from the server, so the first render matches. */
export function NoticeManager({ notices, now }: { notices: NoticeRow[]; now: string }) {
  const router = useRouter();
  const [editing, setEditing] = useState<number | "new" | null>(null);
  const [form, setForm] = useState<NoticeForm>(() => emptyNoticeForm(new Date(now)));
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ bad: boolean; text: string } | null>(null);
  const formRef = useRef<HTMLFormElement>(null);
  const time = new Date(now);
  // While a form is open the list waits: another row would replace unsaved text, and the form would undo a toggle.
  const locked = busy || editing !== null;

  const set =
    <K extends keyof NoticeForm>(key: K) =>
    (e: { target: { value: string } }) =>
      setForm((f) => ({ ...f, [key]: e.target.value }));

  function open(target: number | "new", initial: NoticeForm) {
    setMessage(null);
    setEditing(target);
    setForm(initial);
    setTimeout(() => formRef.current?.querySelector("select")?.focus());
  }

  /** Runs one request; true when it worked. */
  async function run(action: () => PromiseLike<{ error: { code?: string; message: string } | null }>, done: string) {
    setBusy(true);
    setMessage(null);
    try {
      const { error } = await action();
      setMessage(error ? { bad: true, text: appDbError(error) } : { bad: false, text: done });
      if (!error) router.refresh();
      return !error;
    } catch {
      setMessage({ bad: true, text: "সার্ভারে পৌঁছানো গেল না। ইন্টারনেট দেখে আবার চেষ্টা করুন।" });
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function save(e: FormEvent) {
    e.preventDefault();
    if (editing === null) return;
    const built = buildNotice(form, new Date());
    if (!built.ok) {
      setMessage({ bad: true, text: built.error });
      return;
    }
    const table = createClient().from("announcements");
    const saved = await run(
      () => (editing === "new" ? table.insert(built.row) : table.update(built.row).eq("id", editing)),
      "সংরক্ষণ হয়েছে। অ্যাপে ১-২ মিনিটের মধ্যে আসবে।",
    );
    if (saved) setEditing(null);
  }

  async function upload(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    if (!IMAGE_TYPES.includes(file.type) || file.size > IMAGE_MAX_BYTES) {
      setMessage({ bad: true, text: "ছবি PNG, JPG, WebP বা GIF হতে হবে, সর্বোচ্চ ২ MB।" });
      return;
    }
    const bucket = createClient().storage.from(IMAGE_BUCKET);
    const path = `${crypto.randomUUID()}.${file.type.split("/")[1]}`;
    if (await run(() => bucket.upload(path, file, { contentType: file.type }), "ছবি আপলোড হয়েছে।")) {
      setForm((f) => ({ ...f, image_url: bucket.getPublicUrl(path).data.publicUrl }));
    }
  }

  function toggle(n: NoticeRow) {
    void run(
      () =>
        createClient()
          .from("announcements")
          .update({ active: !n.active, updated_at: new Date().toISOString() })
          .eq("id", n.id),
      n.active ? "বন্ধ করা হয়েছে।" : "চালু করা হয়েছে।",
    );
  }

  function remove(n: NoticeRow) {
    if (!window.confirm(`"${n.title}" মুছবেন? পরে আর ফেরত আনা যাবে না।`)) return;
    void run(() => createClient().from("announcements").delete().eq("id", n.id), "মুছে ফেলা হয়েছে।");
  }

  return (
    <div className="space-y-4">
      {editing === null && (
        <button type="button" disabled={busy} onClick={() => open("new", emptyNoticeForm(new Date()))} className={primaryClass}>
          <Plus className="mr-1 size-3.5" aria-hidden /> নতুন নোটিশ বা বিজ্ঞাপন
        </button>
      )}

      {editing !== null && (
        <form
          ref={formRef}
          onSubmit={save}
          className="grid gap-3 rounded-2xl border border-zinc-200 bg-white p-4 sm:grid-cols-2 dark:border-zinc-800 dark:bg-zinc-900"
        >
          <label className={labelClass}>
            ধরন
            <select value={form.kind} onChange={set("kind")} className={inputClass}>
              <option value="notice">নোটিশ</option>
              <option value="ad">বিজ্ঞাপন (অ্যাপে “Ad” লেখা থাকবে)</option>
            </select>
          </label>
          <label className={labelClass}>
            কোথায় দেখাবে
            <select value={form.place} onChange={set("place")} className={inputClass}>
              <option value="popup">পপআপ (অ্যাপ খুললে সামনে আসবে)</option>
              <option value="heading">পেজের উপরে (সব পেজে)</option>
            </select>
          </label>
          <label className={`${labelClass} sm:col-span-2`}>
            শিরোনাম
            <input required maxLength={120} value={form.title} onChange={set("title")} className={inputClass} />
          </label>
          <label className={`${labelClass} sm:col-span-2`}>
            বিস্তারিত (ঐচ্ছিক)
            <textarea rows={4} maxLength={1000} value={form.body} onChange={set("body")} className={inputClass} />
          </label>
          <label className={labelClass}>
            লিংক (ঐচ্ছিক)
            <input value={form.link_url} onChange={set("link_url")} placeholder="https://… বা /tools/syllabus" className={inputClass} />
          </label>
          <label className={labelClass}>
            বাটনের লেখা (ঐচ্ছিক)
            <input maxLength={40} value={form.link_label} onChange={set("link_label")} placeholder="Read more" className={inputClass} />
          </label>
          <div className="space-y-2 sm:col-span-2">
            <label className={labelClass}>
              ছবি (ঐচ্ছিক, সর্বোচ্চ ২ MB)
              <input type="file" accept={IMAGE_TYPES.join(",")} disabled={busy} onChange={upload} className={inputClass} />
            </label>
            <label className={`${labelClass} block`}>
              অথবা ছবির লিংক
              <input value={form.image_url} onChange={set("image_url")} placeholder="https://…" className={inputClass} />
            </label>
            {form.image_url && (
              <div className="flex items-end gap-2">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={form.image_url} alt="বাছাই করা ছবি" className="max-h-40 rounded-lg border border-zinc-200 dark:border-zinc-800" />
                <button type="button" onClick={() => setForm((f) => ({ ...f, image_url: "" }))} className={buttonClass}>
                  ছবি সরান
                </button>
              </div>
            )}
          </div>
          <label className={labelClass}>
            শুরু (বাংলাদেশ সময়)
            <input type="datetime-local" value={form.starts_at} onChange={set("starts_at")} className={inputClass} />
          </label>
          <label className={labelClass}>
            শেষ (খালি রাখলে বন্ধ করা পর্যন্ত চলবে)
            <input type="datetime-local" value={form.ends_at} onChange={set("ends_at")} className={inputClass} />
          </label>
          <label className={labelClass}>
            একজনকে কতবার দেখাবে
            <select value={form.repeat} onChange={set("repeat")} className={inputClass}>
              <option value="once">একবার, বন্ধ করলে আর না</option>
              <option value="daily">প্রতিদিন একবার</option>
            </select>
          </label>
          <label className="flex min-h-9 items-center gap-2 self-end text-xs font-medium text-zinc-700 dark:text-zinc-300">
            <input type="checkbox" checked={form.active} onChange={(e) => setForm((f) => ({ ...f, active: e.target.checked }))} className="size-4" />
            চালু থাকবে
          </label>
          <div className="flex gap-2 sm:col-span-2">
            <button type="submit" disabled={busy} className={primaryClass}>
              {busy ? "অপেক্ষা করুন…" : "সংরক্ষণ"}
            </button>
            <button type="button" disabled={busy} onClick={() => setEditing(null)} className={buttonClass}>
              বাতিল
            </button>
          </div>
        </form>
      )}

      <p role="status" className={`text-sm ${message?.bad ? "text-red-700 dark:text-red-400" : "text-emerald-700 dark:text-emerald-400"}`}>
        {message?.text}
      </p>

      {notices.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-zinc-300 p-6 text-center text-sm text-zinc-500 dark:border-zinc-700">
          এখনো কোনো নোটিশ বা বিজ্ঞাপন নেই।
        </p>
      ) : (
        <ul className="space-y-3">
          {notices.map((n) => {
            const [tone, status] = STATUS[noticeStatus(n, time)];
            return (
              <li key={n.id} className="flex flex-wrap items-start gap-3 rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
                {n.image_url && (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={n.image_url} alt="" className="size-16 rounded-lg object-cover" />
                )}
                <div className="min-w-0 flex-1 basis-56">
                  <p className="font-semibold break-words text-zinc-950 dark:text-zinc-50">{n.title}</p>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    <Badge tone={tone}>{status}</Badge>
                    <Badge tone={n.kind === "ad" ? "purple" : "neutral"}>{KIND_LABELS[n.kind]}</Badge>
                    <Badge>{PLACE_LABELS[n.place]}</Badge>
                  </div>
                  <p className="mt-1.5 text-xs text-zinc-500 dark:text-zinc-400">
                    {formatDateTimeBn(n.starts_at)} থেকে {n.ends_at ? `${formatDateTimeBn(n.ends_at)} পর্যন্ত` : "বন্ধ না করা পর্যন্ত"}
                  </p>
                </div>
                <div className="flex items-center gap-1">
                  <button type="button" disabled={locked} onClick={() => toggle(n)} className={buttonClass} aria-label={`${n.active ? "বন্ধ করুন" : "চালু করুন"}: ${n.title}`}>
                    {n.active ? "বন্ধ করুন" : "চালু করুন"}
                  </button>
                  <button type="button" disabled={locked} onClick={() => open(n.id, noticeToForm(n))} className={iconButtonClass} aria-label={`এডিট: ${n.title}`}>
                    <Pencil className="size-4" aria-hidden />
                  </button>
                  <button type="button" disabled={locked} onClick={() => remove(n)} className={iconButtonClass} aria-label={`মুছুন: ${n.title}`}>
                    <Trash2 className="size-4" aria-hidden />
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
