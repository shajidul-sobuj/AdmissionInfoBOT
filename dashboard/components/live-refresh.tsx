"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, useTransition } from "react";
import { liveAction, readPulse } from "@/lib/live";
import { createClient } from "@/lib/supabase/client";

const TICK_MS = 2_000;
/** Lists with Approve buttons: rows must not move just before a click. */
const MANUAL_PAGES = ["/posts", "/changes", "/extra-posts"];
/** An open editor. The search form (method=get) is not one. */
const EDITOR = "main textarea, main form:not([method=get])";

type LiveState = "live" | "paused" | "offline";
export type Live = { state: LiveState; updating: boolean; hasNew: boolean; refresh: () => void };

/** Keeps the open page up to date by itself. */
export function useLiveRefresh(): Live {
  const router = useRouter();
  const manual = MANUAL_PAGES.includes(usePathname());
  const [state, setState] = useState<LiveState>("live");
  const [hasNew, setHasNew] = useState(false);
  const [updating, startRefresh] = useTransition();

  useEffect(() => {
    const supabase = createClient();
    let stopped = false;
    let busy = false;
    let online = true;
    let pulse: string | null = null;
    let dirty = false;
    let lastCheck = 0;
    let lastInput = 0;
    let lastRefresh = Date.now();

    async function tick() {
      if (busy) return;
      const editing = document.querySelector(EDITOR) !== null;
      setState(!online ? "offline" : editing ? "paused" : "live");
      const action = liveAction({
        now: Date.now(),
        hidden: document.hidden,
        editing,
        manual,
        online,
        lastInput,
        lastCheck,
        lastRefresh,
        dirty,
      });
      if (action === "refresh") {
        dirty = false;
        lastRefresh = Date.now();
        startRefresh(() => router.refresh());
      } else if (action === "check") {
        busy = true;
        lastCheck = Date.now();
        try {
          const next = await readPulse(supabase);
          if (stopped) return;
          dirty ||= pulse !== null && next !== pulse;
          pulse = next;
          online = true;
          setHasNew(manual && dirty);
        } catch {
          online = false;
          if (!stopped) setState("offline");
        } finally {
          busy = false;
        }
      }
    }

    const onInput = () => {
      lastInput = Date.now();
    };
    const onVisible = () => void tick();
    const inputs = ["pointermove", "pointerdown", "keydown", "wheel", "touchmove"] as const;
    inputs.forEach((e) => window.addEventListener(e, onInput, { passive: true }));
    document.addEventListener("visibilitychange", onVisible);
    const timer = setInterval(() => void tick(), TICK_MS);
    return () => {
      stopped = true;
      clearInterval(timer);
      inputs.forEach((e) => window.removeEventListener(e, onInput));
      document.removeEventListener("visibilitychange", onVisible);
      setHasNew(false);
    };
  }, [router, manual]);

  const refresh = () => {
    setHasNew(false);
    startRefresh(() => router.refresh());
  };
  return { state, updating, hasNew, refresh };
}

const BADGE: Record<LiveState, { dot: string; text: string }> = {
  live: { dot: "bg-emerald-500", text: "লাইভ (Live)" },
  paused: { dot: "bg-amber-500", text: "ফর্ম খোলা, আপডেট থেমে আছে" },
  offline: { dot: "bg-red-500", text: "সংযোগ নেই, আবার চেষ্টা হচ্ছে" },
};

export function LiveBadge({ state, updating }: Pick<Live, "state" | "updating">) {
  const { dot, text } = BADGE[state];
  return (
    <span role="status" className="inline-flex items-center gap-1.5 text-xs text-zinc-600 dark:text-zinc-400">
      <span aria-hidden="true" className={`size-2 rounded-full ${dot} ${updating ? "animate-pulse" : ""}`} />
      {text}
    </span>
  );
}

/** On lists with Approve buttons, new rows come in only when the admin asks. */
export function NewItemsButton({ hasNew, refresh }: Pick<Live, "hasNew" | "refresh">) {
  if (!hasNew) return null;
  return (
    <button
      type="button"
      onClick={refresh}
      className="fixed top-24 left-1/2 z-20 min-h-11 -translate-x-1/2 cursor-pointer rounded-full bg-sky-700 px-5 text-sm whitespace-nowrap font-medium text-white shadow-lg hover:bg-sky-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-700 lg:top-4"
    >
      নতুন তথ্য দেখান
    </button>
  );
}
