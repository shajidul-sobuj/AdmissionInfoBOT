"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { useSaved } from "@/lib/use-saved";

const SAFE_SLUG = /^[A-Za-z0-9_-]+$/;

/**
 * Calendar "only saved" filter. Saved items live in the browser, so the server
 * renders everything (with data-slug) and, when `?saved=1` is on, this hides what
 * belongs to universities that are not saved. Without JS the full list shows.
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
  if (!active || !ready) return children;

  const visible = plan.saved.filter((s) => SAFE_SLUG.test(s) && slugs.includes(s));
  if (visible.length === 0) {
    return (
      <div className="empty">
        <strong>{plan.saved.length === 0 ? "এখনো কিছু সেভ করা নেই" : "সেভ করা ভার্সিটির কোনো তারিখ নেই"}</strong>
        <p>
          {plan.saved.length === 0
            ? "তারিখের পাশের তারায় চাপলে ভার্সিটি সেভ হয়।"
            : "এই ফিল্টারে তোমার সেভ করা ভার্সিটির কিছু নেই।"}
        </p>
        <Link href="/timeline" className="btn mt-3">
          Show all dates
        </Link>
      </div>
    );
  }

  const keep = visible.map((s) => `[data-slug="${s}"]`).join(",");
  const scope = "[data-saved-scope]";
  const css = [
    `${scope} [data-slug]:not(${keep}){display:none}`,
    `${scope} section:not(:has(${keep})){display:none}`,
    `${scope} ul:not(:has(${keep})) + .saved-none{display:block}`,
    `${scope} [data-count]{display:none}`,
  ].join("");
  return (
    <div data-saved-scope>
      <style>{css}</style>
      {children}
    </div>
  );
}
