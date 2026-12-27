"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { createClient } from "@/lib/supabase/client";
import { useServerState } from "@/lib/use-server-state";

export function SourceControls({
  sourceId,
  initialEnabled,
  initialTier,
}: {
  sourceId: number;
  initialEnabled: boolean;
  initialTier: number;
}) {
  const router = useRouter();
  const [enabled, setEnabled] = useServerState(initialEnabled);
  const [tier, setTier] = useServerState(initialTier);
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  async function updateSource(patch: { enabled?: boolean; tier?: number }) {
    setBusy(true);
    setErrorMsg(null);
    try {
      const supabase = createClient();
      const { error } = await supabase
        .from("sources")
        .update(patch)
        .eq("id", sourceId);

      if (error) {
        setErrorMsg(error.message);
        return;
      }

      if (patch.enabled !== undefined) setEnabled(patch.enabled);
      if (patch.tier !== undefined) setTier(patch.tier);
      router.refresh();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "আপডেট ব্যর্থ হয়েছে।");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          disabled={busy}
          onClick={() => updateSource({ enabled: !enabled })}
          aria-pressed={enabled}
          className={`rounded-lg px-2.5 py-1 text-xs font-medium transition disabled:opacity-60 ${
            enabled
              ? "bg-emerald-700 text-white hover:bg-emerald-800"
              : "border border-zinc-300 bg-zinc-100 text-zinc-700 hover:bg-zinc-200 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-300"
          }`}
        >
          {enabled ? "চালু (Enabled)" : "বন্ধ (Disabled)"}
        </button>

        <label className="inline-flex items-center gap-1 text-xs text-zinc-600 dark:text-zinc-400">
          <span>Tier</span>
          <select
            disabled={busy}
            value={tier}
            onChange={(e) => {
              const nextTier = Number.parseInt(e.target.value, 10);
              if (nextTier >= 1 && nextTier <= 3) {
                void updateSource({ tier: nextTier });
              }
            }}
            className="rounded-lg border border-zinc-300 bg-white px-2 py-1 font-mono text-xs text-zinc-900 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-100"
          >
            <option value={1}>1 (অফিসিয়াল)</option>
            <option value={2}>2 (সংবাদমাধ্যম)</option>
            <option value={3}>3 (অন্যান্য)</option>
          </select>
        </label>
      </div>

      {errorMsg && (
        <p className="text-xs text-red-700 dark:text-red-300">{errorMsg}</p>
      )}
    </div>
  );
}
