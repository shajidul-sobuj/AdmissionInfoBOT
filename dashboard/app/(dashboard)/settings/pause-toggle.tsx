"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { createClient } from "@/lib/supabase/client";
import { useServerState } from "@/lib/use-server-state";

export function PauseToggle({ initialPaused }: { initialPaused: boolean }) {
  const router = useRouter();
  const [paused, setPaused] = useServerState(initialPaused);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<{
    tone: "success" | "error";
    text: string;
  } | null>(null);

  async function toggle() {
    const nextValue = !paused;
    setBusy(true);
    setFeedback(null);
    try {
      const supabase = createClient();
      const { error } = await supabase.rpc("admin_set_setting", {
        p_key: "paused",
        p_value: nextValue,
      });

      if (error) {
        setFeedback({ tone: "error", text: error.message });
        return;
      }

      setPaused(nextValue);
      setFeedback({
        tone: "success",
        text: nextValue
          ? "অটো-পোস্ট পজ করা হয়েছে (paused = true)।"
          : "অটো-পোস্ট পুনরায় চালু করা হয়েছে (paused = false)।",
      });
      router.refresh();
    } catch (err) {
      setFeedback({
        tone: "error",
        text: err instanceof Error ? err.message : "সেটিং আপডেট ব্যর্থ হয়েছে।",
      });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="text-sm font-semibold text-zinc-950 dark:text-zinc-50">
            অটো-পোস্ট অবস্থা:{" "}
            <span
              className={
                paused
                  ? "text-red-600 dark:text-red-400"
                  : "text-emerald-700 dark:text-emerald-400"
              }
            >
              {paused ? "পজ করা (Paused)" : "চালু আছে (Active)"}
            </span>
          </p>
          <p className="mt-0.5 text-xs text-zinc-600 dark:text-zinc-400">
            পজ করা থাকলে এডিটর কোনো পোস্ট স্বয়ংক্রিয়ভাবে শিডিউল করবে না; সব পোস্ট অনুমোদনের
            অপেক্ষায় জমা থাকবে।
          </p>
        </div>

        <button
          type="button"
          disabled={busy}
          onClick={toggle}
          className={`shrink-0 rounded-xl px-4 py-2 text-xs font-medium text-white transition disabled:opacity-60 ${
            paused
              ? "bg-emerald-700 hover:bg-emerald-800"
              : "bg-red-700 hover:bg-red-800"
          }`}
        >
          {busy
            ? "আপডেট হচ্ছে..."
            : paused
              ? "▶ অটো-পোস্ট চালু করুন (Resume)"
              : "⏸ অটো-পোস্ট পজ করুন (Pause)"}
        </button>
      </div>

      {feedback && (
        <p
          role="status"
          className={`text-xs font-medium ${
            feedback.tone === "error"
              ? "text-red-700 dark:text-red-300"
              : "text-emerald-700 dark:text-emerald-300"
          }`}
        >
          {feedback.text}
        </p>
      )}
    </div>
  );
}
