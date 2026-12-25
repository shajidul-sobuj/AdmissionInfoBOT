"use client";

import { Star } from "lucide-react";
import { useSaved } from "@/lib/use-saved";

/** Star toggle for a university; icon only unless `showLabel`. */
export function SaveButton({ slug, name, showLabel = false }: { slug: string; name: string; showLabel?: boolean }) {
  const { plan, toggle } = useSaved();
  const saved = plan.saved.includes(slug);
  return (
    <button
      type="button"
      aria-pressed={showLabel ? undefined : saved}
      aria-label={showLabel ? undefined : `${name} সেভ করো`}
      onClick={() => toggle(slug)}
      className={showLabel ? `btn ${saved ? "btn-gold" : "btn-primary"}` : `star-btn ${saved ? "on" : ""}`}
    >
      <Star aria-hidden="true" fill={saved ? "currentColor" : "none"} />
      {showLabel && (saved ? "সেভ করা আছে" : "সেভ করো")}
    </button>
  );
}
