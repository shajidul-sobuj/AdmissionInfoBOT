"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { useSaved } from "@/lib/use-saved";

const SAFE_SLUG = /^[A-Za-z0-9_-]+$/;

/**
 * Timeline "only saved" filter. Saved items live in the browser, so the server
 * renders every row (with data-slug) and, when `?saved=1` is on, this hides the
 * rows of institutions that are not saved. Without JS the full list shows.
 */
export function SavedScope({
  active,
  slugs,
  children,
}: {
  active: boolean;
  /** Slugs that have at least one row in the current (type/category-filtered) list. */
  slugs: string[];
  children: ReactNode;
}) {
  const { plan, ready } = useSaved();
  if (!active || !ready) return <>{children}</>;

  const visible = plan.saved.filter((s) => SAFE_SLUG.test(s) && slugs.includes(s));
  if (visible.length === 0) {
    return (
      <div className="border-y border-rule py-6">
        <p className="text-lg font-semibold">
          {plan.saved.length === 0 ? "আপনি এখনো কিছু সেভ করেননি" : "সেভ করা ভার্সিটির কোনো তারিখ নেই"}
        </p>
        <p className="mt-1 text-muted">
          {plan.saved.length === 0
            ? "টাইমলাইনে তারিখের পাশের তারা চাপলে ভার্সিটি সেভ হয়।"
            : "এই ফিল্টারে সেভ করা ভার্সিটির কিছু নেই। ফিল্টার বদলে দেখুন।"}
        </p>
        <Link
          href="/timeline"
          className="mt-3 inline-flex min-h-11 items-center font-semibold text-brand underline underline-offset-4"
        >
          সব তারিখ দেখুন
        </Link>
      </div>
    );
  }

  const keep = visible.map((s) => `[data-slug="${s}"]`);
  const scope = "[data-saved-scope]";
  const css = [
    `${scope} li[data-slug]:not(${keep.join(",")}){display:none}`,
    `${scope} section:not(:has(${keep.map((k) => `li${k}`).join(",")})){display:none}`,
    `${scope} [data-past-count]{display:none}`,
  ].join("");
  return (
    <div data-saved-scope>
      <style>{css}</style>
      {children}
    </div>
  );
}
