"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { hideToast, useToast } from "@/lib/toast";

const STAY_MS = 6000;

/** Short feedback above the menu. It waits while the pointer or the keyboard is on it. */
export function Toaster() {
  const toast = useToast();
  const [held, setHeld] = useState(false);

  useEffect(() => {
    if (!toast || held) return;
    const id = setTimeout(hideToast, STAY_MS);
    return () => clearTimeout(id);
  }, [toast, held]);

  function done(run?: () => void) {
    const from = toast?.from;
    run?.();
    setHeld(false);
    hideToast();
    if (run && from instanceof HTMLElement && from.isConnected) from.focus({ preventScroll: true });
  }

  const action = toast?.action;
  return (
    <div role="status" className="toast-area no-print">
      {toast && (
        <div
          key={toast.id}
          className="toast"
          onPointerEnter={() => setHeld(true)}
          onPointerLeave={() => setHeld(false)}
          onFocus={() => setHeld(true)}
          onBlur={() => setHeld(false)}
        >
          <span>{toast.text}</span>
          {action?.href && (
            <Link href={action.href} onClick={() => done()} className="toast-btn">
              {action.label}
            </Link>
          )}
          {action?.run && (
            <button type="button" onClick={() => done(action.run)} className="toast-btn">
              {action.label}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
