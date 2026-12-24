"use client";

import { Play } from "lucide-react";
import { useState, useTransition } from "react";
import { runNow } from "./actions";

const REASONS: Record<string, string> = {
  not_configured: "GitHub টোকেন সেট করা নেই।",
  too_soon: "এইমাত্র একটি রান হয়েছে, ৫ মিনিট পরে চেষ্টা করুন।",
  network: "GitHub-এ পৌঁছানো যায়নি।",
};

export function RunNowButton() {
  const [pending, start] = useTransition();
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  return (
    <div className="flex flex-col items-start gap-1 sm:items-end">
      <button
        type="button"
        disabled={pending}
        onClick={() =>
          start(async () => {
            const r = await runNow();
            setMsg(
              r.ok
                ? { ok: true, text: "রান শুরু হয়েছে। কয়েক মিনিটে ফল দেখা যাবে।" }
                : { ok: false, text: REASONS[r.reason] ?? `ব্যর্থ (${r.reason})` },
            );
          })
        }
        className="inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-xl bg-zinc-900 px-4 text-sm font-medium text-white transition hover:bg-zinc-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-zinc-900 disabled:opacity-60 dark:bg-zinc-100 dark:text-zinc-950 dark:hover:bg-zinc-300"
      >
        <Play className="size-4" aria-hidden="true" />
        {pending ? "শুরু হচ্ছে..." : "এখনই চালাও"}
      </button>
      {msg && (
        <p role="status" className={`text-xs ${msg.ok ? "text-emerald-700 dark:text-emerald-300" : "text-red-700 dark:text-red-300"}`}>
          {msg.text}
        </p>
      )}
    </div>
  );
}
