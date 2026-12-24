"use client";

import { useId, useState, type ReactNode } from "react";
import { ChevronDown } from "lucide-react";
import { bnDigits } from "@/lib/dates";

export function PastToggle({ count, children }: { count: number; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <section>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen((o) => !o)}
        className="flex min-h-11 w-full items-center gap-2 border-b border-rule text-left font-semibold text-brand"
      >
        <ChevronDown
          size={18}
          aria-hidden="true"
          className={`transition-transform ${open ? "rotate-180" : ""}`}
        />
        অতীত দেখুন<span data-past-count> ({bnDigits(count)})</span>
      </button>
      <div id={id} hidden={!open}>
        {children}
      </div>
    </section>
  );
}
