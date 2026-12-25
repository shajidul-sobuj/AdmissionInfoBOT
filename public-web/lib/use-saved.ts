"use client";

import { useSyncExternalStore } from "react";
import { DEFAULT_PLAN, PLAN_KEY, parsePlan, resave, type OwnDeadline, type PlanState } from "./plan";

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

type ProfilePatch = Partial<Pick<PlanState, "group" | "ssc" | "hsc" | "secondTime">>;

function toggle(slug: string) {
  const cur = getSnapshot();
  if (!cur.saved.includes(slug)) return write({ ...cur, saved: [...cur.saved, slug] });
  const units = { ...cur.units };
  delete units[slug];
  write({ ...cur, saved: cur.saved.filter((s) => s !== slug), units });
}

function undoRemove(slug: string, before: PlanState) {
  write(resave(getSnapshot(), slug, before));
}

function setProfile(p: ProfilePatch) {
  write({ ...getSnapshot(), ...p });
}

function setUnits(slug: string, codes: string[]) {
  const cur = getSnapshot();
  write({ ...cur, units: { ...cur.units, [slug]: codes } });
}

function addDeadline(d: OwnDeadline) {
  const cur = getSnapshot();
  write({ ...cur, deadlines: [...cur.deadlines, d] });
}

function removeDeadline(id: string) {
  const cur = getSnapshot();
  write({ ...cur, deadlines: cur.deadlines.filter((d) => d.id !== id) });
}

/** Removes everything this site stored in the browser: plan, syllabus, theme, last visit. */
function wipe() {
  // The other stores drop what they hold in memory when storage is blocked.
  window.dispatchEvent(new Event("ail:wipe"));
  memoryRaw = null;
  try {
    for (const key of Object.keys(window.localStorage)) {
      if (key.startsWith("ail.")) window.localStorage.removeItem(key);
    }
  } catch {
    // Storage is blocked, so nothing was stored.
  }
  window.dispatchEvent(new Event(CHANGE_EVENT));
  window.dispatchEvent(new Event("ail:syllabus-change"));
  window.dispatchEvent(new Event("ail:notices-change"));
}

const actions = { toggle, undoRemove, setProfile, setUnits, addDeadline, removeDeadline, wipe };

export function useSaved(): { plan: PlanState; ready: boolean } & typeof actions {
  const plan = useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
  // false on the server and while hydrating, true afterwards.
  const ready = useSyncExternalStore(noopSubscribe, () => true, () => false);
  return { plan, ready, ...actions };
}
