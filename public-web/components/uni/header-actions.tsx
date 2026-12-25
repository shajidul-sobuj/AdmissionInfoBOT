"use client";

import Link from "next/link";
import { IfOn } from "../app-context";
import { useState } from "react";
import { CalendarPlus, Scale, Share2 } from "lucide-react";
import { downloadIcs } from "@/lib/calendar-file";
import { myDates, type Uni } from "@/lib/catalog";
import { DEFAULT_PLAN } from "@/lib/plan";
import { useSaved } from "@/lib/use-saved";
import { SaveButton } from "../save-button";

export function HeaderActions({ uni, today }: { uni: Uni; today: string }) {
  const { plan } = useSaved();
  const [message, setMessage] = useState("");
  // This university only: the student's own units when it is saved, every date otherwise.
  const saved = plan.saved.includes(uni.slug);
  const dates = myDates([uni], saved ? { ...plan, deadlines: [] } : { ...DEFAULT_PLAN, saved: [uni.slug] }, today);

  async function share() {
    const url = window.location.href;
    try {
      if (navigator.share) {
        await navigator.share({ title: `${uni.name}: ভর্তির তারিখ ও নিয়ম`, url });
        return;
      }
      await navigator.clipboard.writeText(url);
      setMessage("লিংক কপি হয়েছে");
    } catch (err) {
      if ((err as Error).name !== "AbortError") setMessage(`লিংক কপি হয়নি, নিজে কপি করো: ${url}`);
    }
  }

  return (
    <>
      <div className="uni-hero-actions">
        <SaveButton slug={uni.slug} name={uni.short ?? uni.name} showLabel />
        <button type="button" className="btn" disabled={dates.length === 0} onClick={() => downloadIcs(dates, `${uni.slug}.ics`)}>
          <CalendarPlus aria-hidden="true" />
          Add to calendar
        </button>
        <button type="button" className="btn" onClick={share}>
          <Share2 aria-hidden="true" />
          Share
        </button>
        <IfOn part="/compare">
          <Link href={`/compare?a=${uni.slug}`} className="btn">
            <Scale aria-hidden="true" />
            Compare
          </Link>
        </IfOn>
      </div>
      <p role="status" className="muted break-words">
        {message}
      </p>
    </>
  );
}
