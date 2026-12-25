"use client";

import { Star } from "lucide-react";
import { useState } from "react";
import { showToast } from "@/lib/toast";
import { useSaved } from "@/lib/use-saved";

/** Star toggle for a university; icon only unless `showLabel`. Removing can be undone. */
export function SaveButton({ slug, name, showLabel = false }: { slug: string; name: string; showLabel?: boolean }) {
  const { plan, toggle, undoRemove } = useSaved();
  const [pop, setPop] = useState(false);
  const saved = plan.saved.includes(slug);

  function click() {
    toggle(slug);
    setPop(!saved);
    if (saved) showToast(`${name} রুটিন থেকে সরানো হয়েছে`, { label: "ফিরিয়ে আনো", run: () => undoRemove(slug, plan) });
    else showToast(`${name} তোমার রুটিনে যোগ হয়েছে`, { label: "রুটিন দেখো", href: "/plan" });
  }

  return (
    <button
      type="button"
      aria-pressed={showLabel ? undefined : saved}
      aria-label={showLabel ? undefined : `${name} সেভ করো`}
      onClick={click}
      onAnimationEnd={() => setPop(false)}
      className={`${showLabel ? `btn ${saved ? "btn-gold" : "btn-primary"}` : `star-btn ${saved ? "on" : ""}`} ${pop ? "pop" : ""}`}
    >
      <Star aria-hidden="true" fill={saved ? "currentColor" : "none"} />
      {showLabel && (saved ? "সেভ করা আছে" : "সেভ করো")}
    </button>
  );
}
