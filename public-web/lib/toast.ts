"use client";

import { useSyncExternalStore } from "react";

export type Toast = {
  id: number;
  text: string;
  /** What the student can do about it: undo, or go and see. */
  action?: { label: string; run?: () => void; href?: string };
  /** The control that caused it; gets the keyboard back after undo. */
  from: Element | null;
};

let current: Toast | null = null;
let count = 0;
const listeners = new Set<() => void>();

function set(next: Toast | null) {
  current = next;
  listeners.forEach((l) => l());
}

/** One message at a time: a new one replaces the last. */
export function showToast(text: string, action?: Toast["action"]) {
  set({ id: ++count, text, action, from: document.activeElement });
}

export const hideToast = () => set(null);

const subscribe = (l: () => void) => {
  listeners.add(l);
  return () => listeners.delete(l);
};

export const useToast = () => useSyncExternalStore(subscribe, () => current, () => null);
