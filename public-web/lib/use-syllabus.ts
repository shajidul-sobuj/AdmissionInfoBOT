"use client";

import { useCallback, useSyncExternalStore } from "react";
import { SYLLABUS_KEY, parseSyllabus, type SyllabusItem } from "./syllabus";

// Same pattern as use-saved.ts: empty list on the server and while hydrating,
// stored list after mount; falls back to memory when localStorage throws.

const CHANGE_EVENT = "ail:syllabus-change";
const EMPTY: SyllabusItem[] = [];
const noopSubscribe = () => () => {};

let memoryRaw: string | null = null;
let useMemory = false;
let lastRaw: string | null | undefined;
let lastItems: SyllabusItem[] = EMPTY;

function readRaw(): string | null {
  if (useMemory) return memoryRaw;
  try {
    return window.localStorage.getItem(SYLLABUS_KEY);
  } catch {
    useMemory = true;
    return memoryRaw;
  }
}

if (typeof window !== "undefined") window.addEventListener("ail:wipe", () => (memoryRaw = null));

function getSnapshot(): SyllabusItem[] {
  const raw = readRaw();
  if (raw !== lastRaw) {
    lastRaw = raw;
    lastItems = raw === null ? EMPTY : parseSyllabus(raw);
  }
  return lastItems;
}

function write(items: SyllabusItem[]) {
  const raw = JSON.stringify({ v: 1, items });
  memoryRaw = raw;
  if (!useMemory) {
    try {
      window.localStorage.setItem(SYLLABUS_KEY, raw);
    } catch {
      useMemory = true;
    }
  }
  window.dispatchEvent(new Event(CHANGE_EVENT));
}

function subscribe(onChange: () => void) {
  window.addEventListener(CHANGE_EVENT, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(CHANGE_EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

export function useSyllabus() {
  const items = useSyncExternalStore(subscribe, getSnapshot, () => EMPTY);
  const ready = useSyncExternalStore(noopSubscribe, () => true, () => false);

  const add = useCallback((text: string) => {
    const t = text.trim();
    if (!t) return;
    write([...getSnapshot(), { id: `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`, text: t, done: false }]);
  }, []);
  const toggle = useCallback((id: string, on = "") => {
    write(getSnapshot().map((i) => (i.id === id ? { id, text: i.text, done: !i.done, on } : i)));
  }, []);
  const remove = useCallback((id: string) => {
    write(getSnapshot().filter((i) => i.id !== id));
  }, []);

  return { items, ready, add, toggle, remove };
}
