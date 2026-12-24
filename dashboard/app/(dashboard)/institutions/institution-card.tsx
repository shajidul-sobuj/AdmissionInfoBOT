"use client";

import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Badge, verificationTone } from "@/components/status-badge";
import type {
  AdmissionCycleRow,
  InstitutionRow,
  TimelineEventRow,
  UnitRow,
} from "@/lib/db-types";
import {
  EVENT_TYPE_LABELS,
  formatDateBn,
  formatDateTimeBn,
  safeExternalUrl,
  VERIFICATION_LABELS,
} from "@/lib/format";
import { createClient } from "@/lib/supabase/client";
import { localLogo } from "@/lib/logos";

export type CycleWithChildren = AdmissionCycleRow & {
  units: UnitRow[];
  timeline_events: TimelineEventRow[];
};

export type InstitutionWithCycles = InstitutionRow & {
  admission_cycles: CycleWithChildren[];
};

function CyclePanel({ cycle }: { cycle: CycleWithChildren }) {
  const router = useRouter();
  const [editing, setEditing] = useState(false);
  const [showDetails, setShowDetails] = useState(false);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(
    null,
  );

  const [form, setForm] = useState({
    active: cycle.active,
    status: cycle.status ?? "",
    apply_url: cycle.apply_url ?? "",
    admit_url: cycle.admit_url ?? "",
    result_url: cycle.result_url ?? "",
    application_fee_bn: cycle.application_fee_bn ?? "",
    eligibility_bn: cycle.eligibility_bn ?? "",
    exam_pattern_bn: cycle.exam_pattern_bn ?? "",
    negative_marking_bn: cycle.negative_marking_bn ?? "",
    second_time_bn: cycle.second_time_bn ?? "",
    exam_centers_bn: cycle.exam_centers_bn ?? "",
  });

  const unitMap = new Map(cycle.units.map((u) => [u.id, u]));

  async function saveProfile(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setMsg(null);
    try {
      const supabase = createClient();
      const toNull = (v: string) => (v.trim() ? v.trim() : null);
      const { error } = await supabase
        .from("admission_cycles")
        .update({
          active: form.active,
          status: toNull(form.status),
          apply_url: toNull(form.apply_url),
          admit_url: toNull(form.admit_url),
          result_url: toNull(form.result_url),
          application_fee_bn: toNull(form.application_fee_bn),
          eligibility_bn: toNull(form.eligibility_bn),
          exam_pattern_bn: toNull(form.exam_pattern_bn),
          negative_marking_bn: toNull(form.negative_marking_bn),
          second_time_bn: toNull(form.second_time_bn),
          exam_centers_bn: toNull(form.exam_centers_bn),
          verified_at: new Date().toISOString(),
        })
        .eq("id", cycle.id);

      if (error) {
        setMsg({ tone: "error", text: error.message });
        return;
      }

      setMsg({ tone: "success", text: "সেশন প্রোফাইল সংরক্ষিত হয়েছে।" });
      setEditing(false);
      router.refresh();
    } catch (err) {
      setMsg({
        tone: "error",
        text: err instanceof Error ? err.message : "সংরক্ষণ ব্যর্থ হয়েছে।",
      });
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="rounded-xl border border-zinc-200 bg-zinc-50/70 p-3.5 dark:border-zinc-800 dark:bg-zinc-950/50">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-mono text-sm font-semibold text-zinc-950 dark:text-zinc-50">
            সেশন {cycle.session}
          </span>
          <Badge tone={cycle.active ? "success" : "neutral"}>
            {cycle.active ? "সক্রিয় (Active)" : "নিষ্ক্রিয়"}
          </Badge>
          {cycle.status && <Badge tone="info">{cycle.status}</Badge>}
          <span className="text-xs text-zinc-500">
            ইউনিট: {cycle.units.length} · ইভেন্ট: {cycle.timeline_events.length}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setShowDetails((v) => !v)}
            className="rounded-lg border border-zinc-300 bg-white px-2.5 py-1 text-xs font-medium text-zinc-700 hover:bg-zinc-100 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-300 dark:hover:bg-zinc-800"
          >
            {showDetails ? "ইউনিট ও ইভেন্ট লুকান" : "ইউনিট ও ইভেন্ট দেখুন"}
          </button>
          <button
            type="button"
            onClick={() => setEditing((v) => !v)}
            className="rounded-lg border border-zinc-300 bg-white px-2.5 py-1 text-xs font-medium text-zinc-800 hover:bg-zinc-100 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:bg-zinc-800"
          >
            {editing ? "সম্পাদনা বন্ধ" : "প্রোফাইল সম্পাদনা"}
          </button>
        </div>
      </div>

      {msg && (
        <p
          role="status"
          className={`mt-2 text-xs ${
            msg.tone === "error"
              ? "text-red-700 dark:text-red-300"
              : "text-emerald-700 dark:text-emerald-300"
          }`}
        >
          {msg.text}
        </p>
      )}

      {/* Edit form */}
      {editing && (
        <form
          onSubmit={saveProfile}
          className="mt-3 space-y-3 border-t border-zinc-200 pt-3 dark:border-zinc-800"
        >
          <div className="flex flex-wrap items-center gap-4">
            <label className="inline-flex items-center gap-2 text-xs font-medium text-zinc-800 dark:text-zinc-200">
              <input
                type="checkbox"
                checked={form.active}
                onChange={(e) =>
                  setForm((f) => ({ ...f, active: e.target.checked }))
                }
                className="h-4 w-4 rounded border-zinc-300"
              />
              সক্রিয় সেশন (Active)
            </label>
            <div className="flex items-center gap-2">
              <label className="text-xs text-zinc-600 dark:text-zinc-400">
                স্ট্যাটাস:
              </label>
              <input
                type="text"
                value={form.status}
                onChange={(e) =>
                  setForm((f) => ({ ...f, status: e.target.value }))
                }
                placeholder="যেমন: open / closed"
                className="rounded-lg border border-zinc-300 bg-white px-2.5 py-1 text-xs dark:border-zinc-700 dark:bg-zinc-900"
              />
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            {(
              [
                ["apply_url", "আবেদন URL (apply_url)"],
                ["admit_url", "প্রবেশপত্র URL (admit_url)"],
                ["result_url", "ফলাফল URL (result_url)"],
              ] as const
            ).map(([key, label]) => (
              <div key={key}>
                <label className="block text-xs font-medium text-zinc-700 dark:text-zinc-300">
                  {label}
                </label>
                <input
                  type="url"
                  value={form[key]}
                  onChange={(e) =>
                    setForm((f) => ({ ...f, [key]: e.target.value }))
                  }
                  placeholder="https://..."
                  className="mt-1 w-full rounded-lg border border-zinc-300 bg-white px-2.5 py-1.5 font-mono text-xs dark:border-zinc-700 dark:bg-zinc-900"
                />
              </div>
            ))}
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            {(
              [
                ["application_fee_bn", "আবেদন ফি (application_fee_bn)"],
                ["eligibility_bn", "যোগ্যতা (eligibility_bn)"],
                ["exam_pattern_bn", "পরীক্ষার ধরন (exam_pattern_bn)"],
                ["negative_marking_bn", "নেগেটিভ মার্কিং (negative_marking_bn)"],
                ["second_time_bn", "সেকেন্ড টাইম (second_time_bn)"],
                ["exam_centers_bn", "পরীক্ষা কেন্দ্র (exam_centers_bn)"],
              ] as const
            ).map(([key, label]) => (
              <div key={key}>
                <label className="block text-xs font-medium text-zinc-700 dark:text-zinc-300">
                  {label}
                </label>
                <textarea
                  rows={2}
                  value={form[key]}
                  onChange={(e) =>
                    setForm((f) => ({ ...f, [key]: e.target.value }))
                  }
                  className="mt-1 w-full rounded-lg border border-zinc-300 bg-white px-2.5 py-1.5 text-xs dark:border-zinc-700 dark:bg-zinc-900"
                />
              </div>
            ))}
          </div>

          <div className="flex items-center gap-2">
            <button
              type="submit"
              disabled={saving}
              className="rounded-xl bg-zinc-900 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-zinc-800 disabled:opacity-60 dark:bg-zinc-100 dark:text-zinc-950 dark:hover:bg-zinc-200"
            >
              {saving ? "সংরক্ষণ হচ্ছে..." : "পরিবর্তন সংরক্ষণ করুন"}
            </button>
            <button
              type="button"
              onClick={() => setEditing(false)}
              className="rounded-xl border border-zinc-300 px-3 py-1.5 text-xs text-zinc-700 hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-300"
            >
              বাতিল
            </button>
          </div>
        </form>
      )}

      {/* Read-only units & timeline events */}
      {showDetails && (
        <div className="mt-3 space-y-4 border-t border-zinc-200 pt-3 dark:border-zinc-800">
          {/* Quick profile summary */}
          <div className="grid gap-2 text-xs sm:grid-cols-2">
            {cycle.application_fee_bn && (
              <p>
                <span className="font-medium text-zinc-500">ফি:</span>{" "}
                {cycle.application_fee_bn}
              </p>
            )}
            {cycle.eligibility_bn && (
              <p>
                <span className="font-medium text-zinc-500">যোগ্যতা:</span>{" "}
                {cycle.eligibility_bn}
              </p>
            )}
            {cycle.exam_pattern_bn && (
              <p>
                <span className="font-medium text-zinc-500">পরীক্ষার ধরন:</span>{" "}
                {cycle.exam_pattern_bn}
              </p>
            )}
            {cycle.verified_at && (
              <p>
                <span className="font-medium text-zinc-500">সর্বশেষ যাচাই:</span>{" "}
                {formatDateTimeBn(cycle.verified_at)}
              </p>
            )}
          </div>

          {/* Units (read-only) */}
          <div>
            <p className="text-xs font-semibold text-zinc-700 dark:text-zinc-300">
              ইউনিটসমূহ (Units — Read-only)
            </p>
            {cycle.units.length === 0 ? (
              <p className="mt-1 text-xs text-zinc-500">কোনো ইউনিট নেই।</p>
            ) : (
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {cycle.units.map((u) => (
                  <span
                    key={u.id}
                    className="rounded-lg border border-zinc-200 bg-white px-2.5 py-1 text-xs dark:border-zinc-700 dark:bg-zinc-900"
                  >
                    <strong className="font-mono">{u.code}</strong>
                    {u.name_bn ? ` — ${u.name_bn}` : ""}
                  </span>
                ))}
              </div>
            )}
          </div>

          {/* Timeline events (read-only) */}
          <div>
            <p className="text-xs font-semibold text-zinc-700 dark:text-zinc-300">
              টাইমলাইন ইভেন্ট (Timeline Events — Read-only)
            </p>
            {cycle.timeline_events.length === 0 ? (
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
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800">
                    {cycle.timeline_events.map((ev) => {
                      const unit = ev.unit_id ? unitMap.get(ev.unit_id) : null;
                      return (
                        <tr key={ev.id}>
                          <td className="whitespace-nowrap px-3 py-2 font-medium">
                            {EVENT_TYPE_LABELS[ev.event_type] ?? ev.event_type}
                          </td>
                          <td className="whitespace-nowrap px-3 py-2 font-mono">
                            {unit ? unit.code : "সব"}
                          </td>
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
                              {VERIFICATION_LABELS[ev.verification] ??
                                ev.verification}
                            </Badge>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export function InstitutionCard({
  institution,
}: {
  institution: InstitutionWithCycles;
}) {
  const router = useRouter();
  const [addingCycle, setAddingCycle] = useState(false);
  const [sessionText, setSessionText] = useState("");
  const [activeToggle, setActiveToggle] = useState(true);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const safeOfficial = safeExternalUrl(institution.official_url);

  async function handleAddCycle(e: FormEvent) {
    e.preventDefault();
    const session = sessionText.trim();
    if (!session) return;

    setSaving(true);
    setErrorMsg(null);
    try {
      const supabase = createClient();
      const { error } = await supabase.from("admission_cycles").insert({
        institution_id: institution.id,
        session,
        active: activeToggle,
      });

      if (error) {
        setErrorMsg(error.message);
        return;
      }

      setSessionText("");
      setActiveToggle(true);
      setAddingCycle(false);
      router.refresh();
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "সেশন যোগ করতে সমস্যা হয়েছে।",
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <article className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-xs sm:p-5 dark:border-zinc-800 dark:bg-zinc-900">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex items-start gap-3">
          {localLogo(institution.logo_url) && (
            <Image
              src={localLogo(institution.logo_url)!}
              alt=""
              width={40}
              height={40}
              className="size-10 shrink-0 rounded-lg bg-white object-contain p-0.5"
            />
          )}
          <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-base font-semibold text-zinc-950 dark:text-zinc-50">
              {institution.name_bn}
            </h2>
            {institution.short && (
              <span className="rounded bg-zinc-100 px-1.5 py-0.5 font-mono text-xs font-semibold text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300">
                {institution.short}
              </span>
            )}
            <Badge tone={institution.active ? "success" : "neutral"}>
              {institution.active ? "Active" : "Inactive"}
            </Badge>
            <Badge tone="neutral">{institution.category}</Badge>
          </div>
          <p className="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">
            {institution.name_en} ·{" "}
            <span className="font-mono">{institution.slug}</span>
            {safeOfficial && (
              <>
                {" · "}
                <a
                  href={safeOfficial}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-sky-700 underline underline-offset-2 dark:text-sky-400"
                >
                  অফিসিয়াল সাইট ↗
                </a>
              </>
            )}
          </p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => setAddingCycle((v) => !v)}
          className="shrink-0 rounded-xl border border-zinc-300 bg-white px-3 py-1.5 text-xs font-medium text-zinc-800 hover:bg-zinc-100 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:bg-zinc-800"
        >
          {addingCycle ? "বন্ধ করুন" : "+ নতুন সেশন যোগ করুন (Add cycle)"}
        </button>
      </div>

      {/* Add cycle form */}
      {addingCycle && (
        <form
          onSubmit={handleAddCycle}
          className="mt-3 flex flex-wrap items-end gap-3 rounded-xl border border-zinc-200 bg-zinc-50 p-3 dark:border-zinc-800 dark:bg-zinc-950"
        >
          <div>
            <label className="block text-xs font-medium text-zinc-700 dark:text-zinc-300">
              সেশন (যেমন: 2026-27)
            </label>
            <input
              type="text"
              required
              maxLength={16}
              value={sessionText}
              onChange={(e) => setSessionText(e.target.value)}
              placeholder="2026-27"
              className="mt-1 rounded-lg border border-zinc-300 bg-white px-2.5 py-1.5 font-mono text-xs dark:border-zinc-700 dark:bg-zinc-900"
            />
          </div>

          <label className="inline-flex items-center gap-2 pb-1.5 text-xs font-medium text-zinc-700 dark:text-zinc-300">
            <input
              type="checkbox"
              checked={activeToggle}
              onChange={(e) => setActiveToggle(e.target.checked)}
              className="h-4 w-4 rounded border-zinc-300"
            />
            সক্রিয় (Active)
          </label>

          <button
            type="submit"
            disabled={saving}
            className="rounded-xl bg-zinc-900 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-zinc-800 disabled:opacity-60 dark:bg-zinc-100 dark:text-zinc-950"
          >
            {saving ? "যোগ হচ্ছে..." : "সেশন তৈরি করুন"}
          </button>

          {errorMsg && (
            <p className="w-full text-xs text-red-700 dark:text-red-300">
              {errorMsg}
            </p>
          )}
        </form>
      )}

      {/* Cycles list */}
      <div className="mt-4 space-y-2.5">
        {institution.admission_cycles.length === 0 ? (
          <p className="text-xs text-zinc-500">কোনো ভর্তি সেশন যোগ করা হয়নি।</p>
        ) : (
          institution.admission_cycles.map((cycle) => (
            <CyclePanel key={cycle.id} cycle={cycle} />
          ))
        )}
      </div>
    </article>
  );
}
