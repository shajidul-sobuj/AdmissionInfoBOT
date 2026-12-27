"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { createClient } from "@/lib/supabase/client";
import { useServerState } from "@/lib/use-server-state";

export function AgentToggle({
  settingKey,
  nameBn,
  initialEnabled,
  confirmOffBn,
}: {
  settingKey: string;
  nameBn: string;
  initialEnabled: boolean;
  confirmOffBn?: string;
}) {
  const router = useRouter();
  const [enabled, setEnabled] = useServerState(initialEnabled);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function toggle() {
    const next = !enabled;
    if (!next && confirmOffBn && !window.confirm(confirmOffBn)) return;
    setBusy(true);
    setError(null);
    setEnabled(next); // optimistic
    const { error: rpcError } = await createClient().rpc("admin_set_setting", {
      p_key: settingKey,
      p_value: next,
    });
    setBusy(false);
    if (rpcError) {
      setEnabled(!next);
      setError(rpcError.message);
      return;
    }
    router.refresh();
  }

  return (
    <div className="flex flex-col items-end gap-1">
      <button
        type="button"
        role="switch"
        aria-checked={enabled}
        aria-label={`${nameBn} ${enabled ? "চালু" : "বন্ধ"}`}
        disabled={busy}
        onClick={toggle}
        className={`relative inline-flex h-7 w-12 min-w-12 cursor-pointer items-center rounded-full transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-zinc-900 disabled:opacity-60 dark:focus-visible:outline-zinc-100 ${
          enabled ? "bg-emerald-600" : "bg-zinc-300 dark:bg-zinc-700"
        }`}
      >
        <span
          className={`inline-block size-5 rounded-full bg-white shadow transition-transform ${
            enabled ? "translate-x-6" : "translate-x-1"
          }`}
        />
      </button>
      {error && (
        <p role="alert" className="max-w-40 text-right text-xs text-red-700 dark:text-red-300">
          {error}
        </p>
      )}
    </div>
  );
}
