"use client";

import { useSyncExternalStore } from "react";

// Ticked rows of the document checklist. Wiping all data fires the same event.
const KEY = "ail.docs.v1";
const EVENT = "ail:syllabus-change";
let memory = "[]";
let useMemory = false;

if (typeof window !== "undefined") window.addEventListener("ail:wipe", () => (memory = "[]"));

function read(): string {
  if (useMemory) return memory;
  try {
    return window.localStorage.getItem(KEY) ?? "[]";
  } catch {
    return memory;
  }
}

function parse(raw: string): string[] {
  try {
    const list: unknown = JSON.parse(raw);
    return Array.isArray(list) ? list.filter((x): x is string => typeof x === "string") : [];
  } catch {
    return [];
  }
}

function toggle(id: string) {
  const now = parse(read());
  memory = JSON.stringify(now.includes(id) ? now.filter((x) => x !== id) : [...now, id]);
  try {
    window.localStorage.setItem(KEY, memory);
  } catch {
    // Storage is blocked or full: the ticks last until the page closes.
    useMemory = true;
  }
  window.dispatchEvent(new Event(EVENT));
}

function subscribe(onChange: () => void) {
  window.addEventListener(EVENT, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

export function useChecked() {
  return { checked: parse(useSyncExternalStore(subscribe, read, () => "[]")), toggle };
}
