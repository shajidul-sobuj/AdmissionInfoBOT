"use client";

import Link from "next/link";
import { useState } from "react";
import { Check, Search, X } from "lucide-react";
import type { Uni } from "@/lib/catalog";
import { bnDigits, formatDayBn } from "@/lib/dates";
import { evaluateCycle, RESULT_LABELS } from "@/lib/eligibility";
import { CATEGORY_LABELS } from "@/lib/labels";
import { profileOf } from "@/lib/plan";
import { matchUni } from "@/lib/search";
import { useSaved } from "@/lib/use-saved";
import { Bubble, Logo, Unchecked } from "./bits";
import { DropMenu } from "./drop-menu";
import { SaveButton } from "./save-button";

const TONE = { brand: "pill-brand", danger: "pill-bad", muted: "pill-muted" } as const;

const VIEWS = [
  { key: "all", label: "All" },
  { key: "mine", label: "Eligible" },
  { key: "open", label: "Open now" },
  { key: "saved", label: "Saved" },
] as const;

export function UniversitySearch({ unis, today }: { unis: Uni[]; today: string }) {
  const [q, setQ] = useState("");
  const [cat, setCat] = useState("");
  const [view, setView] = useState<(typeof VIEWS)[number]["key"]>("all");
  const { plan, ready } = useSaved();
  const profile = profileOf(plan);
  const hasRules = unis.some((u) => u.rules);

  const categories = [...new Set(unis.map((u) => u.category).filter((c): c is string => !!c && c in CATEGORY_LABELS))].sort();
  const shown = unis
    .map((u) => ({ u, result: profile ? evaluateCycle(u.rules, profile, u.secondTimeText).result : null }))
    .filter(
      ({ u, result }) =>
        matchUni(q, u) &&
        (!cat || u.category === cat) &&
        (view !== "open" || u.open) &&
        (view !== "saved" || plan.saved.includes(u.slug)) &&
        (view !== "mine" || result === "yes" || result === "maybe"),
    );
  function clear() {
    setQ("");
    setCat("");
    setView("all");
  }

  return (
    <>
      <label className="search mb-3">
        <Search aria-hidden="true" />
        <span className="sr-only">Search universities</span>
        <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="নাম বা সংক্ষেপ, যেমন খুবি বা KU" autoComplete="off" />
      </label>
      <div className="card filters mb-4">
        <div role="group" aria-label="Filter universities" className="tabs">
          {VIEWS.filter((v) => v.key !== "mine" || hasRules).map((v) => (
            <button key={v.key} type="button" aria-pressed={view === v.key} onClick={() => setView(v.key)}>
              {v.label}
            </button>
          ))}
        </div>
        <div className="filters-row">
          <DropMenu label="University type" value={cat ? CATEGORY_LABELS[cat] : "All types"} on={!!cat}>
            {["", ...categories].map((c) => (
              <button key={c} type="button" aria-pressed={cat === c} onClick={() => setCat(c)}>
                {c ? CATEGORY_LABELS[c] : "All types"}
                {cat === c && <Check size={16} aria-hidden="true" />}
              </button>
            ))}
          </DropMenu>
          {(q || cat || view !== "all") && (
            <button type="button" className="link link-row" onClick={clear}>
              <X size={16} aria-hidden="true" />
              Clear
            </button>
          )}
          <p className="muted ml-auto" role="status">
            {bnDigits(shown.length)} universities
          </p>
        </div>
      </div>

      {shown.length === 0 ? (
        <div className="empty">
          <p>
          {view === "mine" && !profile
            ? "কোথায় তুমি যোগ্য দেখতে আগে জিপিএ সেট করো।"
            : view === "saved" && plan.saved.length === 0
            ? "এখনো কিছু সেভ করা নেই। কার্ডের তারায় চাপলে এখানে জমা হবে।"
            : "কিছু পাওয়া যায়নি। অন্য বানানে লেখো বা ফিল্টার তুলে দাও।"}
          </p>
          {view === "mine" && ready && !profile && (
            <Link href="/plan" className="btn btn-primary mr-2 mt-3">
              Set GPA
            </Link>
          )}
          <button type="button" className="btn mt-3" onClick={clear}>
            Show all
          </button>
        </div>
      ) : (
        <ul className="uni-grid">
          {shown.map(({ u, result }) => {
            const next = u.dates.find((d) => d.date >= today);
            return (
              <li key={u.slug} className="uni-card">
                <div className="uni-card-top">
                  <Logo src={u.logo} name={u.short ?? u.name} />
                  <div className="min-w-0 flex-1">
                    <Link href={`/u/${u.slug}`} className="uni-card-name uni-card-link">
                      {u.name}
                    </Link>
                    {u.short && <p className="uni-card-short">{u.short}</p>}
                  </div>
                  <SaveButton slug={u.slug} name={u.short ?? u.name} />
                </div>
                <div className="uni-card-foot">
                  <span className={`pill plain ${TONE[u.stage.tone]}`}>{u.stage.label}</span>
                  {result && result !== "unknown" && (
                    <span className="inline-flex items-center gap-2 text-sm font-semibold">
                      <Bubble result={result} small label={false} />
                      {RESULT_LABELS[result]}
                    </span>
                  )}
                </div>
                {result && result !== "unknown" && u.unchecked && <Unchecked />}
                {next && (
                  <p className="uni-next">
                    <span>
                      {next.label}
                      {next.unit && ` (${next.unit})`}
                    </span>
                    <b>
                      {formatDayBn(next.date).day} {formatDayBn(next.date).month}
                    </b>
                  </p>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </>
  );
}
