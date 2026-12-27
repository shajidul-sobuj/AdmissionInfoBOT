"use client";

import { Pencil, Plus } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Badge } from "@/components/status-badge";
import { appDbError } from "@/lib/app-control";
import { formatDateTimeBn } from "@/lib/format";
import { createClient } from "@/lib/supabase/client";
import { sanitizeTelegramHtml, telegramHtmlProblem } from "@/lib/telegram-html";
import { buttonClass, inputClass, primaryClass } from "../institutions/unit-editor";

export type ExtraRow = {
  id: number;
  kind: "motivation" | "tip" | "question";
  fits: "season" | "off_season" | "any" | "exam_eve";
  text: string;
  status: "draft" | "approved" | "off";
  used_at: string | null;
};

const KINDS = { motivation: "মোটিভেশন", tip: "পড়ার টিপস", question: "প্রশ্ন" } as const;
const FITS = {
  any: "যেকোনো সময়",
  season: "ভর্তির মৌসুমে",
  off_season: "মৌসুমের বাইরে",
  exam_eve: "পরীক্ষার আগের রাতে",
} as const;
const TABS = { draft: "অনুমোদন বাকি", approved: "যাওয়ার অপেক্ষায়", used: "চলে গেছে", off: "বন্ধ" } as const;
type Tab = keyof typeof TABS;
const MAX_LENGTH = 3500;

const tabOf = (p: ExtraRow): Tab => (p.used_at ? "used" : p.status);
const emptyForm = { kind: "motivation", fits: "any", text: "" } as Pick<ExtraRow, "kind" | "fits" | "text">;
const labelClass = "text-xs font-medium text-zinc-700 dark:text-zinc-300";

export function ExtraPosts({ posts, on }: { posts: ExtraRow[]; on: boolean }) {
  const router = useRouter();
  const [tab, setTab] = useState<Tab>(() => (posts.some((p) => tabOf(p) === "draft") ? "draft" : "approved"));
  const [editing, setEditing] = useState<number | "new" | null>(null);
  const [form, setForm] = useState(emptyForm);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ bad: boolean; text: string } | null>(null);
  const shown = posts.filter((p) => tabOf(p) === tab);
  const locked = busy || editing !== null;

  type Answer = { error: { code?: string; message: string } | null; data?: unknown };
  /** Runs one request; true when it worked. An empty answer means the bot sent that post in the meantime. */
  async function run(action: () => PromiseLike<Answer>, done: string) {
    setBusy(true);
    setMessage(null);
    try {
      const { error, data } = await action();
      const gone = !error && Array.isArray(data) && data.length === 0;
      if (error) setMessage({ bad: true, text: appDbError(error) });
      else if (gone) setMessage({ bad: true, text: "এই পোস্ট এর মধ্যে চ্যানেলে চলে গেছে, তাই বদলানো যায়নি।" });
      else setMessage({ bad: false, text: done });
      router.refresh();
      return !error && !gone;
    } catch {
      setMessage({ bad: true, text: "সার্ভারে পৌঁছানো গেল না। ইন্টারনেট দেখে আবার চেষ্টা করুন।" });
      return false;
    } finally {
      setBusy(false);
    }
  }

  const update = (ids: number[], values: Partial<ExtraRow>) =>
    createClient()
      .from("extra_posts")
      .update({ ...values, updated_at: new Date().toISOString() })
      .in("id", ids)
      .is("used_at", null)
      .select("id");

  function setStatus(ids: number[], status: ExtraRow["status"]) {
    if (ids.length > 1 && !window.confirm(`${ids.length}টি পোস্ট অনুমোদন করবেন? সময় হলে এগুলো একটা একটা করে চ্যানেলে যাবে।`)) return;
    void run(() => update(ids, { status }), status === "approved" ? `${ids.length}টি অনুমোদন হয়েছে।` : "বন্ধ করা হয়েছে, এটা চ্যানেলে যাবে না।");
  }

  function open(target: number | "new", initial: typeof emptyForm) {
    setMessage(null);
    setEditing(target);
    setForm({ kind: initial.kind, fits: initial.fits, text: initial.text });
  }

  async function save(e: FormEvent) {
    e.preventDefault();
    if (editing === null) return;
    const text = form.text.trim();
    const problem = !text ? "লেখা খালি রাখা যাবে না।" : telegramHtmlProblem(text);
    if (problem) {
      setMessage({ bad: true, text: problem });
      return;
    }
    const row = { ...form, text };
    const saved = await run(
      () => (editing === "new" ? createClient().from("extra_posts").insert({ ...row, status: "approved" }) : update([editing], row)),
      editing === "new" ? "যোগ হয়েছে, সময় হলে চ্যানেলে যাবে।" : "সংরক্ষণ হয়েছে।",
    );
    if (saved) setEditing(null);
  }

  const editor = (
    <form onSubmit={save} className="grid gap-3 rounded-2xl border border-zinc-300 bg-white p-4 sm:grid-cols-2 dark:border-zinc-700 dark:bg-zinc-900">
      <label className={labelClass}>
        ধরন
        <select value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value as ExtraRow["kind"] })} className={inputClass}>
          {Object.entries(KINDS).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
        </select>
      </label>
      <label className={labelClass}>
        কখন যাবে
        <select value={form.fits} onChange={(e) => setForm({ ...form, fits: e.target.value as ExtraRow["fits"] })} className={inputClass}>
          {Object.entries(FITS).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
        </select>
      </label>
      <label className={`${labelClass} sm:col-span-2`}>
        লেখা (মোটা করতে &lt;b&gt;লেখা&lt;/b&gt;, উত্তর লুকাতে &lt;tg-spoiler&gt;উত্তর&lt;/tg-spoiler&gt;)
        <textarea autoFocus rows={9} maxLength={MAX_LENGTH} value={form.text} onChange={(e) => setForm({ ...form, text: e.target.value })} className={`${inputClass} text-sm leading-relaxed`} />
      </label>
      <div className="flex gap-2 sm:col-span-2">
        <button type="submit" disabled={busy} className={primaryClass}>{busy ? "অপেক্ষা করুন…" : "সংরক্ষণ"}</button>
        <button type="button" disabled={busy} onClick={() => setEditing(null)} className={buttonClass}>বাতিল</button>
      </div>
    </form>
  );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
        <p className="text-sm font-semibold">
          এই পোস্টগুলো পাঠানো: <span className={on ? "text-emerald-700 dark:text-emerald-400" : "text-red-700 dark:text-red-400"}>{on ? "চালু (On)" : "বন্ধ (Off)"}</span>
        </p>
        <button
          type="button"
          disabled={locked}
          onClick={() =>
            void run(
              () => createClient().rpc("admin_set_setting", { p_key: "extra_posts", p_value: !on }),
              on ? "বন্ধ করা হয়েছে। ভর্তির খবর আগের মতোই যাবে।" : "চালু করা হয়েছে।",
            )
          }
          className={buttonClass}
        >
          {on ? "বন্ধ করুন" : "চালু করুন"}
        </button>
      </div>

      <div className="flex flex-wrap gap-2">
        {(Object.keys(TABS) as Tab[]).map((t) => (
          <button
            key={t}
            type="button"
            aria-pressed={tab === t}
            disabled={editing !== null}
            onClick={() => setTab(t)}
            className={`min-h-9 rounded-full px-3 text-xs font-medium ${
              tab === t
                ? "bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-900"
                : "border border-zinc-300 text-zinc-700 hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-300 dark:hover:bg-zinc-800"
            }`}
          >
            {TABS[t]} ({posts.filter((p) => tabOf(p) === t).length})
          </button>
        ))}
      </div>

      <div className="flex flex-wrap gap-2">
        {tab === "draft" && shown.length > 1 && (
          <button type="button" disabled={locked} onClick={() => setStatus(shown.map((p) => p.id), "approved")} className={primaryClass}>
            সবগুলো অনুমোদন করুন ({shown.length})
          </button>
        )}
        <button type="button" disabled={locked} onClick={() => open("new", emptyForm)} className={buttonClass}>
          <Plus className="size-3.5" aria-hidden /> নিজে একটা লিখুন
        </button>
      </div>

      <p role="status" className={`text-sm ${message?.bad ? "text-red-700 dark:text-red-400" : "text-emerald-700 dark:text-emerald-400"}`}>
        {message?.text}
      </p>
      {editing === "new" && editor}

      {shown.length === 0 && (
        <p className="rounded-2xl border border-dashed border-zinc-300 p-6 text-center text-sm text-zinc-500 dark:border-zinc-700">এখানে কোনো পোস্ট নেই।</p>
      )}
      <ul className="grid gap-3 lg:grid-cols-2">
        {shown.map((p) => (
          <li key={p.id} className="min-w-0">
            {editing === p.id ? (
              editor
            ) : (
              <article className="flex h-full flex-col gap-3 rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
                <div className="flex flex-wrap gap-1.5">
                  <Badge tone="info">{KINDS[p.kind]}</Badge>
                  <Badge>{FITS[p.fits]}</Badge>
                  {p.used_at && <Badge tone="success">{formatDateTimeBn(p.used_at)}</Badge>}
                </div>
                <div
                  className="flex-1 text-sm leading-relaxed break-words whitespace-pre-wrap [&_tg-spoiler]:rounded [&_tg-spoiler]:bg-zinc-200 [&_tg-spoiler]:px-1 dark:[&_tg-spoiler]:bg-zinc-700"
                  dangerouslySetInnerHTML={{ __html: sanitizeTelegramHtml(p.text) }}
                />
                {!p.used_at && (
                  <div className="flex flex-wrap gap-2">
                    {p.status !== "approved" && (
                      <button type="button" disabled={locked} onClick={() => setStatus([p.id], "approved")} className={primaryClass}>অনুমোদন</button>
                    )}
                    <button type="button" disabled={locked} onClick={() => open(p.id, p)} className={buttonClass}>
                      <Pencil className="size-3.5" aria-hidden /> এডিট
                    </button>
                    {p.status !== "off" && (
                      <button type="button" disabled={locked} onClick={() => setStatus([p.id], "off")} className={buttonClass}>
                        {p.status === "draft" ? "বাদ দিন" : "বন্ধ করুন"}
                      </button>
                    )}
                  </div>
                )}
              </article>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
