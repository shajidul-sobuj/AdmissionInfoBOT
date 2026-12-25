"use client";

import { useSyncExternalStore } from "react";
import { dhakaToday, formatDayBn } from "@/lib/dates";

function subscribe(check: () => void) {
  const id = setInterval(check, 60_000);
  document.addEventListener("visibilitychange", check);
  return () => {
    clearInterval(id);
    document.removeEventListener("visibilitychange", check);
  };
}

/** The date in Dhaka now, which moves on in an offline copy or a tab left open overnight. */
export const useToday = (today: string) => useSyncExternalStore(subscribe, () => dhakaToday(new Date()), () => today);

/** Says so when the page was made on another day: an offline copy, or a tab left open overnight. */
export function StaleNote({ today }: { today: string }) {
  const now = useToday(today);
  if (now === today) return null;
  return (
    <div role="alert" className="clash warn mb-4">
      <div>
        <b>এই পেজ {formatDayBn(today).full} তারিখের</b>
        <p>“কত দিন বাকি” এখন আর ঠিক নেই, তারিখ দেখে হিসাব করো। ইন্টারনেট থাকলে Reload।</p>
        <button type="button" className="btn mt-2" onClick={() => window.location.reload()}>
          Reload
        </button>
      </div>
    </div>
  );
}
