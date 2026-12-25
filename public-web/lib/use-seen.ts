"use client";

import { useSyncExternalStore } from "react";
import type { Seen } from "./app-config";

export const SEEN_KEY = "ail.notices.v1";
const EVENT = "ail:notices-change";
const NONE: Seen = {};

// Used when storage is blocked: what was closed is then remembered for this visit only.
let memory: string | null = null;
let useMemory = false;
let lastRaw: string | null = null;
let last: Seen = NONE;

function read(): Seen {
  let raw = memory;
  if (!useMemory) {
    try {
      raw = window.localStorage.getItem(SEEN_KEY);
    } catch {
      useMemory = true;
    }
  }
  if (raw !== lastRaw) {
    lastRaw = raw;
    try {
      const v: unknown = JSON.parse(raw ?? "{}");
      last = v && typeof v === "object" && !Array.isArray(v) ? (v as Seen) : NONE;
    } catch {
      last = NONE;
    }
  }
  return last;
}

export function markSeen(id: number, day: string) {
  // Ids grow, so integer-key order keeps the newest 50.
  const next = Object.fromEntries(Object.entries({ ...read(), [id]: day }).slice(-50));
  memory = JSON.stringify(next);
  if (!useMemory) {
    try {
      window.localStorage.setItem(SEEN_KEY, memory);
    } catch {
      useMemory = true;
    }
  }
  window.dispatchEvent(new Event(EVENT));
}

function subscribe(change: () => void) {
  const wipe = () => {
    memory = null;
    change();
  };
  window.addEventListener(EVENT, change);
  window.addEventListener("storage", change);
  window.addEventListener("ail:wipe", wipe);
  return () => {
    window.removeEventListener(EVENT, change);
    window.removeEventListener("storage", change);
    window.removeEventListener("ail:wipe", wipe);
  };
}

/** Null on the server and while hydrating. */
export const useSeen = () => useSyncExternalStore<Seen | null>(subscribe, read, () => null);
