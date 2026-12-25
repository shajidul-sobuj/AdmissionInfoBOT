"use client";

import Link from "next/link";
import { useState } from "react";
import { Search } from "lucide-react";
import type { Uni } from "@/lib/catalog";
import { bnDigits, formatDayBn } from "@/lib/dates";
import { evaluateCycle, RESULT_LABELS } from "@/lib/eligibility";
import { CATEGORY_LABELS } from "@/lib/labels";
import { profileOf } from "@/lib/plan";
import { matchUni } from "@/lib/search";
import { useSaved } from "@/lib/use-saved";
import { Bubble, Logo } from "./bits";
import { SaveButton } from "./save-button";

const TONE = { brand: "pill-brand", danger: "pill-bad", muted: "pill-muted" } as const;

function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button type="button" aria-pressed={on} onClick={onClick} className={`chip ${on ? "active" : ""}`}>
      {children}
    </button>
  );
}

export function UniversitySearch({ unis, today }: { unis: Uni[]; today: string }) {
  const [q, setQ] = useState("");
  const [cat, setCat] = useState("");
  const [only, setOnly] = useState({ mine: false, open: false, saved: false });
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
        (!only.open || u.open) &&
        (!only.saved || plan.saved.includes(u.slug)) &&
        (!only.mine || result === "yes" || result === "maybe"),
    );
  function clear() {
    setQ("");
    setCat("");
    setOnly({ mine: false, open: false, saved: false });
  }
  const flip = (k: keyof typeof only) => () => setOnly({ ...only, [k]: !only[k] });

  return (
    <>
      <label className="search mb-3">
        <Search aria-hidden="true" />
        <span className="sr-only">ভার্সিটি খোঁজো</span>
        <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="নাম বা সংক্ষেপ, যেমন খুবি বা KU" autoComplete="off" />
      </label>
      <div role="group" aria-label="ফিল্টার" className="mb-2 flex flex-wrap gap-2">
        {hasRules &&
          (ready && !profile ? (
            <Link href="/#form" className="chip">
              আমি যোগ্য (আগে জিপিএ দাও)
            </Link>
          ) : (
            <Chip on={only.mine} onClick={flip("mine")}>
              আমি যোগ্য
            </Chip>
          ))}
        <Chip on={only.open} onClick={flip("open")}>
          আবেদন চলছে
        </Chip>
        <Chip on={only.saved} onClick={flip("saved")}>
          সেভ করা
        </Chip>
      </div>
      <div role="group" aria-label="ধরন" className="flex flex-wrap gap-2">
        <Chip on={cat === ""} onClick={() => setCat("")}>
          সব ধরন
        </Chip>
        {categories.map((c) => (
          <Chip key={c} on={cat === c} onClick={() => setCat(cat === c ? "" : c)}>
            {CATEGORY_LABELS[c]}
          </Chip>
        ))}
      </div>

      <p className="muted my-3" role="status">
        {bnDigits(shown.length)}টি ভার্সিটি
      </p>

      {shown.length === 0 ? (
        <div className="empty">
          <p>
          {only.saved && plan.saved.length === 0
            ? "এখনো কিছু সেভ করা নেই। কার্ডের তারায় চাপলে এখানে জমা হবে।"
            : "কিছু পাওয়া যায়নি। অন্য বানানে লেখো বা ফিল্টার তুলে দাও।"}
          </p>
          <button type="button" className="btn mt-3" onClick={clear}>
            সব ভার্সিটি দেখাও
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
