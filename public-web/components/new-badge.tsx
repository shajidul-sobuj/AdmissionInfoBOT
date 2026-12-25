"use client";

import { useEffect, useSyncExternalStore } from "react";
import { isNew, SEEN_KEY } from "@/lib/seen";

const subscribe = () => () => {};

function readSeen(): string | null {
  try {
    return localStorage.getItem(SEEN_KEY);
  } catch {
    return null;
  }
}

/** "নতুন" on what appeared since the last visit to this page. */
export function NewBadge({ ts }: { ts: string | null }) {
  const seen = useSyncExternalStore(subscribe, readSeen, () => null);
  return isNew(ts, seen) ? <span className="new-dot">নতুন</span> : null;
}

/** Remembers the visit when the student leaves, so the badges stay while they read. */
export function MarkSeen() {
  useEffect(() => {
    const opened = new Date().toISOString();
    const save = () => {
      try {
        localStorage.setItem(SEEN_KEY, opened);
      } catch {
        // Storage is blocked: nothing is ever marked new.
      }
    };
    window.addEventListener("pagehide", save);
    return () => {
      window.removeEventListener("pagehide", save);
      save();
    };
  }, []);
  return null;
}
