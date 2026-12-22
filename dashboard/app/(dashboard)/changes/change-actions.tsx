"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { createClient } from "@/lib/supabase/client";

export function ChangeActions({
  changeId,
  adminEmail,
}: {
  changeId: number;
  adminEmail: string;
}) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{
    tone: "success" | "error";
    text: string;
  } | null>(null);

  async function decide(decision: "approve" | "reject") {
    setBusy(true);
    setMessage(null);
    try {
      const supabase = createClient();
      const { data, error } = await supabase.rpc("admin_decide_change", {
        p_id: changeId,
        p_decision: decision,
        p_actor: `dashboard:${adminEmail}`,
      });

      if (error) {
        setMessage({ tone: "error", text: error.message });
        return;
      }

      const status = String(data ?? "");
      setMessage({
        tone: "success",
        text:
          status === "applied"
            ? "পরিবর্তন প্রয়োগ করা হয়েছে (applied)।"
            : status === "rejected"
              ? "পরিবর্তন বাতিল করা হয়েছে।"
              : `বর্তমান অবস্থা: ${status}`,
      });
      router.refresh();
    } catch (err) {
      setMessage({
        tone: "error",
        text: err instanceof Error ? err.message : "ত্রুটি হয়েছে।",
      });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          disabled={busy}
          onClick={() => decide("approve")}
          className="rounded-xl bg-emerald-700 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-emerald-800 disabled:opacity-60"
        >
          {busy ? "প্রক্রিয়াধীন..." : "✅ অনুমোদন (Approve)"}
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => decide("reject")}
          className="rounded-xl border border-red-300 bg-red-50 px-3 py-1.5 text-xs font-medium text-red-800 transition hover:bg-red-100 disabled:opacity-60 dark:border-red-900 dark:bg-red-950/60 dark:text-red-200 dark:hover:bg-red-950"
        >
          ❌ বাতিল (Reject)
        </button>
      </div>
      {message && (
        <p
          role="status"
          className={`text-xs ${
            message.tone === "error"
              ? "text-red-700 dark:text-red-300"
              : "text-emerald-700 dark:text-emerald-300"
          }`}
        >
          {message.text}
        </p>
      )}
    </div>
  );
}
