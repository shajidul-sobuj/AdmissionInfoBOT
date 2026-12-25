"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { appDbError, buildConfig, SWITCHES, type AppConfig } from "@/lib/app-control";
import { createClient } from "@/lib/supabase/client";
import { inputClass, primaryClass } from "../institutions/unit-editor";

const labelClass = "block text-xs font-medium text-zinc-700 dark:text-zinc-300";
const cardClass = "rounded-2xl border border-zinc-200 bg-white p-5 dark:border-zinc-800 dark:bg-zinc-900";
const headClass = "text-base font-semibold text-zinc-950 dark:text-zinc-50";
const checkClass = "flex min-h-9 items-center gap-2 text-sm text-zinc-800 dark:text-zinc-200";

export function AppForm({ initial, savedAt }: { initial: AppConfig; savedAt: string | null }) {
  const [form, setForm] = useState(initial);
  const [version, setVersion] = useState(savedAt);
  const [wasOff, setWasOff] = useState(initial.maintenance);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ bad: boolean; text: string } | null>(null);

  function change(p: Partial<AppConfig>) {
    setMessage(null);
    setForm((f) => ({ ...f, ...p }));
  }
  const show = (key: string, on: boolean) =>
    change({ hidden: on ? form.hidden.filter((k) => k !== key) : [...form.hidden, key] });

  async function save(e: FormEvent) {
    e.preventDefault();
    const built = buildConfig(form);
    if (!built.ok) {
      setMessage({ bad: true, text: built.error });
      return;
    }
    if (built.row.maintenance && !wasOff && !window.confirm("পুরো পাবলিক অ্যাপ বন্ধ করে রক্ষণাবেক্ষণের বার্তা দেখাবেন?")) return;
    setBusy(true);
    try {
      const supabase = createClient();
      const readVersion = () => supabase.from("settings").select("updated_at").eq("key", "public_app").maybeSingle();
      // All settings are saved together, so an older tab would undo what was changed since.
      const before = await readVersion();
      if (!before.error && (before.data?.updated_at ?? null) !== version) {
        setMessage({ bad: true, text: "এর মধ্যে অন্য কোথাও থেকে সেটিং বদলানো হয়েছে। পেজটা রিলোড করে আবার বদলান।" });
        return;
      }
      const error = before.error ?? (await supabase.rpc("admin_set_setting", { p_key: "public_app", p_value: built.row })).error;
      if (error) {
        setMessage({ bad: true, text: appDbError(error) });
        return;
      }
      setForm(built.row);
      setWasOff(built.row.maintenance);
      setMessage({ bad: false, text: "সংরক্ষণ হয়েছে। অ্যাপে ১-২ মিনিটের মধ্যে আসবে।" });
      setVersion((await readVersion()).data?.updated_at ?? null);
    } catch {
      setMessage({ bad: true, text: "সার্ভারে পৌঁছানো গেল না। ইন্টারনেট দেখে আবার চেষ্টা করুন।" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={save} className="space-y-4">
      <section className={cardClass}>
        <h2 className={headClass}>অ্যাপ চালু বা বন্ধ</h2>
        <label className={`${checkClass} mt-2`}>
          <input type="checkbox" className="size-4" checked={form.maintenance} onChange={(e) => change({ maintenance: e.target.checked })} />
          রক্ষণাবেক্ষণ মোড: সব পেজের বদলে শুধু একটা বার্তা দেখাবে
        </label>
        <label className={`${labelClass} mt-2`}>
          বার্তা (খালি রাখলে সাধারণ বার্তা)
          <input maxLength={200} value={form.maintenance_text} onChange={(e) => change({ maintenance_text: e.target.value })} className={inputClass} />
        </label>
      </section>

      <section className={cardClass}>
        <h2 className={headClass}>হোম পেজের লেখা</h2>
        <p className="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">খালি রাখলে অ্যাপ নিজেই লেখে, যেমন “এই সপ্তাহে ৫টি ভর্তি পরীক্ষা”।</p>
        <label className={`${labelClass} mt-3`}>
          বড় শিরোনাম
          <input maxLength={100} value={form.hero_title} onChange={(e) => change({ hero_title: e.target.value })} className={inputClass} />
        </label>
        <label className={`${labelClass} mt-3`}>
          নিচের লেখা
          <textarea rows={2} maxLength={240} value={form.hero_text} onChange={(e) => change({ hero_text: e.target.value })} className={inputClass} />
        </label>
      </section>

      <section className={cardClass}>
        <h2 className={headClass}>কী কী দেখাবে</h2>
        <p className="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">টিক তুলে দিলে অ্যাপ থেকে সরে যাবে। শিক্ষার্থীর সেভ করা তথ্য মুছবে না।</p>
        <div className="mt-3 grid gap-4 sm:grid-cols-2">
          {SWITCHES.map((g) => (
            <fieldset key={g.title}>
              <legend className={labelClass}>{g.title}</legend>
              {g.items.map((i) => (
                <label key={i.key} className={checkClass}>
                  <input type="checkbox" className="size-4" checked={!form.hidden.includes(i.key)} onChange={(e) => show(i.key, e.target.checked)} />
                  {i.label}
                </label>
              ))}
            </fieldset>
          ))}
        </div>
      </section>

      <section className={cardClass}>
        <h2 className={headClass}>যোগাযোগ</h2>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <label className={labelClass}>
            টেলিগ্রাম চ্যানেলের লিংক
            <input value={form.channel_url} onChange={(e) => change({ channel_url: e.target.value })} placeholder="https://t.me/Admission_Info_Lagbe" className={inputClass} />
          </label>
          <label className={labelClass}>
            ইমেইল
            <input value={form.email} onChange={(e) => change({ email: e.target.value })} placeholder="admissioninfolagbe@gmail.com" className={inputClass} />
          </label>
        </div>
      </section>

      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" disabled={busy} className={primaryClass}>
          {busy ? "সংরক্ষণ হচ্ছে…" : "সব সংরক্ষণ করুন"}
        </button>
        <p role="status" className={`text-sm ${message?.bad ? "text-red-700 dark:text-red-400" : "text-emerald-700 dark:text-emerald-400"}`}>
          {message?.text}
        </p>
      </div>

      <p className="text-sm text-zinc-600 dark:text-zinc-400">
        পপআপ আর বিজ্ঞাপন আছে{" "}
        <Link href="/notices" className="font-medium underline">
          নোটিশ ও বিজ্ঞাপন
        </Link>{" "}
        পেজে, আর তারিখ, ইউনিট ও প্রতিষ্ঠান চালু বা বন্ধ করা যায়{" "}
        <Link href="/institutions" className="font-medium underline">
          প্রতিষ্ঠান ও সেশন
        </Link>{" "}
        পেজে।
      </p>
    </form>
  );
}
