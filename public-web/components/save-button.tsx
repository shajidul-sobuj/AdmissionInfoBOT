"use client";

import { Star } from "lucide-react";
import { useSaved } from "@/lib/use-saved";

/**
 * Star toggle for an institution. Icon-only by default (the label is for
 * screen readers); `showLabel` adds the visible text.
 */
export function SaveButton({
  slug,
  name,
  showLabel = false,
}: {
  slug: string;
  name: string;
  showLabel?: boolean;
}) {
  const { plan, toggle } = useSaved();
  const saved = plan.saved.includes(slug);
  const label = saved ? "সেভ করা হয়েছে" : "সেভ করুন";
  return (
    <button
      type="button"
      aria-pressed={saved}
      onClick={() => toggle(slug)}
      className={`inline-flex min-h-11 min-w-11 items-center justify-center gap-2 rounded-full px-2 ${
        saved ? "text-brand" : "text-muted hover:text-ink"
      }`}
    >
      <Star
        size={22}
        aria-hidden="true"
        className="transition-transform active:scale-90"
        fill={saved ? "currentColor" : "none"}
      />
      <span className={showLabel ? "text-base" : "sr-only"}>
        {label}
        <span className="sr-only"> — {name}</span>
      </span>
    </button>
  );
}
