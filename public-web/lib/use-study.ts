"use client";

import { useSyncExternalStore } from "react";
import { dhakaToday } from "./dates";
import type { Group } from "./plan";
import { DEFAULT_STUDY, STUDY_KEY, parseStudy, type StudyState } from "./study";

// Same pattern as use-saved.ts.

const CHANGE_EVENT = "ail:syllabus-change";
const noopSubscribe = () => () => {};

let memoryRaw: string | null = null;
let useMemory = false;
let lastRaw: string | null | undefined;
let last: StudyState = DEFAULT_STUDY;

if (typeof window !== "undefined") window.addEventListener("ail:wipe", () => (memoryRaw = null));

function readRaw(): string | null {
  if (useMemory) return memoryRaw;
  try {
    return window.localStorage.getItem(STUDY_KEY);
  } catch {
    useMemory = true;
    return memoryRaw;
  }
}

function getSnapshot(): StudyState {
  const raw = readRaw();
  if (raw !== lastRaw) {
    lastRaw = raw;
    last = parseStudy(raw);
  }
  return last;
}

function patch(p: Partial<StudyState>) {
  const raw = JSON.stringify({ ...getSnapshot(), ...p });
  memoryRaw = raw;
  if (!useMemory) {
    try {
      window.localStorage.setItem(STUDY_KEY, raw);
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

const setGroup = (group: Group) => patch({ group });
const setDeadline = (deadline: string | null) => patch({ deadline, start: dhakaToday(new Date()) });

function toggleSubject(id: string) {
  const { subjects } = getSnapshot();
  patch({ subjects: subjects.includes(id) ? subjects.filter((s) => s !== id) : [...subjects, id], start: dhakaToday(new Date()) });
}

/** `on` is the day it was finished, or "" for a chapter finished before planning. */
function setDone(ids: string[], done: boolean, on: string) {
  const next = { ...getSnapshot().done };
  for (const id of ids) {
    if (!done) delete next[id];
    else next[id] ??= on;
  }
  patch(on ? { done: next } : { done: next, start: dhakaToday(new Date()) });
}

const actions = { setGroup, setDeadline, toggleSubject, setDone };

export function useStudy(): { study: StudyState; ready: boolean } & typeof actions {
  const study = useSyncExternalStore(subscribe, getSnapshot, () => DEFAULT_STUDY);
  const ready = useSyncExternalStore(noopSubscribe, () => true, () => false);
  return { study, ready, ...actions };
}
