"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { ChevronDown } from "lucide-react";

/** A small menu of links or buttons. Opens without JavaScript too; with it, a choice, a tap outside or Escape closes it. */
export function DropMenu({ label, value, on, children }: { label: string; value: string; on: boolean; children: ReactNode }) {
  const ref = useRef<HTMLDetailsElement>(null);

  useEffect(() => {
    const outside = (e: PointerEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) ref.current.open = false;
    };
    const escape = (e: KeyboardEvent) => {
      if (e.key !== "Escape" || !ref.current?.open) return;
      ref.current.open = false;
      ref.current.querySelector("summary")?.focus();
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, []);

  return (
    <details ref={ref} className="drop">
      <summary className={`chip ${on ? "active" : ""}`}>
        <span className="sr-only">{label}: </span>
        {value}
        <ChevronDown size={16} aria-hidden="true" />
      </summary>
      <nav
        aria-label={label}
        className="drop-list"
        onClick={(e) => {
          if (!ref.current || !(e.target as Element).closest("a, button")) return;
          ref.current.open = false;
          ref.current.querySelector("summary")?.focus();
        }}
      >
        {children}
      </nav>
    </details>
  );
}
