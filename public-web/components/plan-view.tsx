"use client";

import Link from "next/link";
import { useState } from "react";
import { CalendarPlus, TriangleAlert } from "lucide-react";
import { bnDigits, formatDayBn } from "@/lib/dates";
import { buildIcs } from "@/lib/ics";
import { GROUPS, findClashes, parseFeeTaka, parseGpa, type Group } from "@/lib/plan";
import { useSaved } from "@/lib/use-saved";
import { EmptyState } from "./empty-state";
import { SaveButton } from "./save-button";

export type PlanEvent = {
  id: number;
  date: string;
  endDate: string | null;
  type: string;
  label: string;
  unit: string | null;
  url: string | null;
};

export type PlanInstitution = {
  slug: string;
  name: string;
  fee: string | null;
  events: PlanEvent[];
};

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="mt-8">
      <h2 className="mb-2 text-2xl font-bold">{title}</h2>
      {children}
    </section>
  );
}

function GpaField({
  label,
  value,
  onCommit,
}: {
  label: string;
  value: number | null;
  onCommit: (v: number | null) => void;
}) {
  const [text, setText] = useState(value === null ? "" : bnDigits(value));
  const parsed = parseGpa(text);
  const invalid = parsed === undefined;
  return (
    <label className="block">
      <span className="text-sm text-muted">{label}</span>
      <input
        type="text"
        inputMode="decimal"
        value={text}
        aria-invalid={invalid}
        placeholder="যেমন ৪.৮৩"
        onChange={(e) => {
          setText(e.target.value);
          const p = parseGpa(e.target.value);
          if (p !== undefined) onCommit(p);
        }}
        className="mt-1 block min-h-11 w-full rounded border border-rule bg-surface px-3 text-base"
      />
      {invalid && <span className="text-sm text-danger">০ থেকে ৫ এর মধ্যে একটি সংখ্যা দিন</span>}
    </label>
  );
}

function Profile() {
  const { plan, setProfile } = useSaved();
  return (
    <Section title="আমার তথ্য">
      <p className="mb-3 text-muted">
        গ্রুপ ও জিপিএ শুধু এই ফোন বা ব্রাউজারেই থাকে। কোনো সার্ভারে পাঠানো হয় না, কোনো অ্যাকাউন্টও লাগে না।
      </p>
      <fieldset className="mb-4">
        <legend className="mb-1 text-sm text-muted">গ্রুপ</legend>
        <div className="flex flex-wrap gap-2">
          {[{ key: null, label: "বলতে চাই না" }, ...GROUPS].map((g) => {
            const active = plan.group === g.key;
            return (
              <button
                key={g.key ?? "none"}
                type="button"
                aria-pressed={active}
                onClick={() => setProfile({ group: g.key as Group | null })}
                className={`min-h-11 rounded-full border px-4 text-base ${
                  active
                    ? "border-brand bg-brand font-semibold text-surface"
                    : "border-rule bg-surface text-ink hover:border-brand"
                }`}
              >
                {g.label}
              </button>
            );
          })}
        </div>
      </fieldset>
      <div className="grid grid-cols-2 gap-3">
        <GpaField label="এসএসসি জিপিএ" value={plan.ssc} onCommit={(v) => setProfile({ ssc: v })} />
        <GpaField label="এইচএসসি জিপিএ" value={plan.hsc} onCommit={(v) => setProfile({ hsc: v })} />
      </div>
    </Section>
  );
}

function downloadIcs(insts: PlanInstitution[]) {
  const rows = insts.flatMap((i) =>
    i.events.map((e) => ({
      uid: `event-${e.id}@admission-info-lagbe`,
      date: e.date,
      endDate: e.endDate,
      title: `${i.name} · ${e.label}${e.unit ? ` (${e.unit})` : ""}`,
      url: e.url,
    })),
  );
  const blob = new Blob([buildIcs(rows, new Date())], { type: "text/calendar;charset=utf-8" });
  const href = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = href;
  a.download = "admission-plan.ics";
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(href), 1000);
}

export function PlanView({ institutions }: { institutions: PlanInstitution[] }) {
  const { plan, ready } = useSaved();
  const mine = plan.saved
    .map((slug) => institutions.find((i) => i.slug === slug))
    .filter((i): i is PlanInstitution => !!i);

  const clashes = findClashes(
    mine.flatMap((i) =>
      i.events
        .filter((e) => e.type === "exam")
        .map((e) => ({ slug: i.slug, date: e.date, label: i.name + (e.unit ? ` (${e.unit})` : "") })),
    ),
  );

  let total = 0;
  let counted = 0;
  const asText: { slug: string; name: string; text: string | null }[] = [];
  for (const i of mine) {
    const taka = parseFeeTaka(i.fee);
    if (taka === null) asText.push({ slug: i.slug, name: i.name, text: i.fee });
    else {
      total += taka;
      counted += 1;
    }
  }
  const eventCount = mine.reduce((n, i) => n + i.events.length, 0);

  return (
    <>
      <Profile key={ready ? "ready" : "loading"} />

      <Section title="সেভ করা ভার্সিটি">
        {!ready ? (
          <p className="text-muted">লোড হচ্ছে…</p>
        ) : mine.length === 0 ? (
          <>
            <EmptyState
              title="এখনো কিছু সেভ করা হয়নি"
              body="টাইমলাইনে ভার্সিটির পাশের তারা চাপলে এখানে জমা হবে। তারিখ বদলালে চ্যানেলে জানানো হয়।"
            />
            <Link
              href="/timeline"
              className="mt-3 inline-flex min-h-11 items-center font-semibold text-brand underline underline-offset-4"
            >
              টাইমলাইন দেখুন
            </Link>
          </>
        ) : (
          <ul>
            {mine.map((i) => {
              const next = i.events[0];
              return (
                <li key={i.slug} className="flex items-center justify-between gap-2 border-b border-rule py-2">
                  <div className="min-w-0">
                    <p className="font-semibold">{i.name}</p>
                    <p className="text-sm text-muted">
                      {next
                        ? `${next.label}${next.unit ? ` (${next.unit})` : ""} · ${formatDayBn(next.date).full}`
                        : "আসন্ন কোনো যাচাইকৃত তারিখ নেই"}
                    </p>
                  </div>
                  <SaveButton slug={i.slug} name={i.name} />
                </li>
              );
            })}
          </ul>
        )}
      </Section>

      {ready && clashes.length > 0 && (
        <Section title="পরীক্ষার সংঘর্ষ">
          <ul>
            {clashes.map((c) => (
              <li key={`${c.date}${c.a}${c.b}`} className="flex gap-2 border-b border-rule py-3">
                <TriangleAlert size={20} className="mt-1 shrink-0 text-brand" aria-hidden="true" />
                <p>
                  <span className="font-semibold">
                    {c.kind === "same_day" ? "একই দিনে পরীক্ষা" : "পরপর দুই দিন পরীক্ষা"}
                  </span>
                  <br />
                  {c.a} ও {c.b} · {formatDayBn(c.date).full}
                  {c.kind === "next_day" && " থেকে"}
                </p>
              </li>
            ))}
          </ul>
        </Section>
      )}

      {ready && mine.length > 0 && (
        <>
          <Section title="মোট আবেদন ফি">
            {counted > 0 ? (
              <p className="font-date text-5xl leading-tight">
                {bnDigits(total.toLocaleString("en-US"))}
                <span className="ml-2 font-sans text-lg font-normal">টাকা</span>
              </p>
            ) : (
              <p className="text-muted">যোগ করার মতো একক ফি পাওয়া যায়নি।</p>
            )}
            {counted > 0 && (
              <p className="text-sm text-muted">{bnDigits(counted)}টি ভার্সিটির ফি যোগ করা হয়েছে</p>
            )}
            {asText.length > 0 && (
              <>
                <p className="mt-3 text-sm text-muted">যোগ করা যায়নি (ইউনিটভেদে আলাদা বা তথ্য নেই):</p>
                <ul>
                  {asText.map((f) => (
                    <li key={f.slug} className="border-b border-rule">
                      <Link
                        href={`/u/${f.slug}`}
                        className="inline-flex min-h-11 items-center font-semibold text-brand underline underline-offset-2"
                      >
                        {f.name}
                      </Link>
                      : {f.text?.trim() || "ফি যাচাই হয়নি"}
                    </li>
                  ))}
                </ul>
              </>
            )}
          </Section>

          <Section title="ক্যালেন্ডার">
            <button
              type="button"
              disabled={eventCount === 0}
              onClick={() => downloadIcs(mine)}
              className="inline-flex min-h-11 items-center gap-2 rounded-full bg-brand px-5 font-semibold text-surface disabled:opacity-50"
            >
              <CalendarPlus size={20} aria-hidden="true" />
              ফোনের ক্যালেন্ডারে যোগ করুন
            </button>
            <p className="mt-2 text-sm text-muted">
              {eventCount === 0
                ? "সেভ করা ভার্সিটির আসন্ন তারিখ নেই।"
                : `${bnDigits(eventCount)}টি তারিখ, প্রতিটির আগের দিন রিমাইন্ডারসহ।`}
            </p>
          </Section>
        </>
      )}
    </>
  );
}
