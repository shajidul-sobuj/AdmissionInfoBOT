"use client";

import { useCallback, useSyncExternalStore } from "react";
import { DEFAULT_PLAN, PLAN_KEY, parsePlan, type PlanState } from "./plan";

// Browser-only store over localStorage. useSyncExternalStore gives the default
// plan on the server and during hydration, then the stored one after mount, so
// there is no hydration mismatch. Components on the same page stay in sync via
// a custom event (same tab) and the "storage" event (other tabs).

const CHANGE_EVENT = "ail:plan-change";

// Used when localStorage throws (private mode, blocked storage): the plan then
// lives only for this page visit instead of crashing.
let memoryRaw: string | null = null;
let useMemory = false;

let lastRaw: string | null | undefined;
let lastPlan: PlanState = DEFAULT_PLAN;

function readRaw(): string | null {
  if (useMemory) return memoryRaw;
  try {
    return window.localStorage.getItem(PLAN_KEY);
  } catch {
    useMemory = true;
    return memoryRaw;
  }
}

function getSnapshot(): PlanState {
  const raw = readRaw();
  if (raw !== lastRaw) {
    lastRaw = raw;
    lastPlan = raw === null ? DEFAULT_PLAN : parsePlan(raw);
  }
  return lastPlan;
}

function write(next: PlanState) {
  const raw = JSON.stringify(next);
  memoryRaw = raw;
  if (!useMemory) {
    try {
      window.localStorage.setItem(PLAN_KEY, raw);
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

const getServerSnapshot = () => DEFAULT_PLAN;
const noopSubscribe = () => () => {};

export function useSaved(): {
  plan: PlanState;
  ready: boolean;
  toggle(slug: string): void;
  setProfile(p: Partial<Pick<PlanState, "group" | "ssc" | "hsc">>): void;
} {
  const plan = useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
  // false on the server and while hydrating, true afterwards.
  const ready = useSyncExternalStore(noopSubscribe, () => true, () => false);

  const toggle = useCallback((slug: string) => {
    const cur = getSnapshot();
    write({
      ...cur,
      saved: cur.saved.includes(slug) ? cur.saved.filter((s) => s !== slug) : [...cur.saved, slug],
    });
  }, []);

  const setProfile = useCallback((p: Partial<Pick<PlanState, "group" | "ssc" | "hsc">>) => {
    write({ ...getSnapshot(), ...p });
  }, []);

  return { plan, ready, toggle, setProfile };
}
