"use client";

import Link from "next/link";
import { useState } from "react";
import { Search } from "lucide-react";
import { bnDigits } from "@/lib/dates";
import { CATEGORY_LABELS } from "@/lib/labels";
import { useSaved } from "@/lib/use-saved";
import { EmptyState } from "./empty-state";
import { SaveButton } from "./save-button";

export type UniversityItem = {
  slug: string;
  name_bn: string;
  name_en: string | null;
  short: string | null;
  category: string | null;
  aliases: string[];
  logo: string | null;
  stage: { label: string; tone: "brand" | "danger" | "muted" };
  applying: boolean;
};

const TONE = {
  brand: "text-brand font-semibold",
  danger: "text-danger font-semibold",
  muted: "text-muted",
} as const;

function Toggle({ on, onClick, children }: { on: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={onClick}
      className={`min-h-11 rounded-full border px-4 text-base ${
        on ? "border-brand bg-brand font-semibold text-surface" : "border-rule bg-surface text-ink hover:border-brand"
      }`}
    >
      {children}
    </button>
  );
}

export function UniversitySearch({ items }: { items: UniversityItem[] }) {
  const [q, setQ] = useState("");
  const [cat, setCat] = useState("");
  const [onlySaved, setOnlySaved] = useState(false);
  const [onlyApplying, setOnlyApplying] = useState(false);
  const { plan, ready } = useSaved();

  const categories = [...new Set(items.map((i) => i.category).filter((c): c is string => !!c && c in CATEGORY_LABELS))].sort();
  const needle = q.trim().toLowerCase();
  const shown = items.filter(
    (i) =>
      (!needle ||
        [i.name_bn, i.name_en, i.short, ...i.aliases].some((s) => s?.toLowerCase().includes(needle))) &&
      (!cat || i.category === cat) &&
      (!onlySaved || !ready || plan.saved.includes(i.slug)) &&
      (!onlyApplying || i.applying),
  );

  return (
    <div>
      <label className="relative block">
        <span className="sr-only">ভার্সিটি খুঁজুন</span>
        <Search size={20} aria-hidden="true" className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
        <input
          type="search"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="নাম বা সংক্ষেপ লিখুন (যেমন খুবি, ku)"
          className="min-h-11 w-full rounded-lg border border-rule bg-surface py-2 pl-10 pr-3 text-base"
        />
      </label>

      <div className="mt-3 flex flex-wrap gap-2">
        <Toggle on={onlySaved} onClick={() => setOnlySaved(!onlySaved)}>শুধু সেভ করা</Toggle>
        <Toggle on={onlyApplying} onClick={() => setOnlyApplying(!onlyApplying)}>আবেদন চলছে</Toggle>
      </div>
      {categories.length > 1 && (
        <div role="group" aria-label="ক্যাটাগরি" className="mt-3 flex flex-wrap gap-2">
          <Toggle on={cat === ""} onClick={() => setCat("")}>সব</Toggle>
          {categories.map((c) => (
            <Toggle key={c} on={cat === c} onClick={() => setCat(cat === c ? "" : c)}>
              {CATEGORY_LABELS[c]}
            </Toggle>
          ))}
        </div>
      )}

      <p className="mt-4 text-sm text-muted" aria-live="polite">
        {bnDigits(shown.length)}টি ভার্সিটি
      </p>

      {shown.length === 0 ? (
        <EmptyState
          title="কিছু পাওয়া যায়নি"
          body={
            onlySaved && ready && plan.saved.length === 0
              ? "আপনি এখনো কোনো ভার্সিটি সেভ করেননি। তালিকায় নামের পাশের তারা চাপুন।"
              : "অন্য নামে খুঁজুন বা ফিল্টার সরান। না পেলে চ্যানেলে জানতে পারেন।"
          }
        />
      ) : (
        <ul>
          {shown.map((i) => (
            <li key={i.slug} className="flex items-center gap-1 border-b border-rule">
              <Link href={`/u/${i.slug}`} className="flex min-h-11 min-w-0 flex-1 items-center gap-3 py-2">
                {i.logo ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={i.logo} alt="" width={40} height={40} className="size-10 shrink-0 rounded object-contain" />
                ) : (
                  <span aria-hidden="true" className="size-10 shrink-0 rounded border border-rule" />
                )}
                <span className="min-w-0">
                  <span className="block font-semibold">
                    {i.name_bn}
                    {i.short && <span className="font-normal text-muted"> ({i.short})</span>}
                  </span>
                  <span className={`block text-sm ${TONE[i.stage.tone]}`}>{i.stage.label}</span>
                </span>
              </Link>
              <SaveButton slug={i.slug} name={i.short ?? i.name_bn} />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
