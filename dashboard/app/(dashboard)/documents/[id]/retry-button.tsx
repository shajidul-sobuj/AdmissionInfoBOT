"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { createClient } from "@/lib/supabase/client";

export function RetryDocumentButton({ documentId }: { documentId: number }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<{
    tone: "success" | "error";
    text: string;
  } | null>(null);

  async function handleRetry() {
    setBusy(true);
    setFeedback(null);
    try {
      const supabase = createClient();
      const { error } = await supabase
        .from("documents")
        .update({
          status: "fetched",
          error: null,
          attempts: 0,
        })
        .eq("id", documentId);

      if (error) {
        setFeedback({ tone: "error", text: error.message });
        return;
      }

      setFeedback({
        tone: "success",
        text: "ডকুমেন্টটি fetched অবস্থায় রিসেট করা হয়েছে; পরবর্তী রানে আবার বিশ্লেষণ হবে।",
      });
      router.refresh();
    } catch (err) {
      setFeedback({
        tone: "error",
        text: err instanceof Error ? err.message : "রিসেট করতে সমস্যা হয়েছে।",
      });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-2">
      <button
        type="button"
        disabled={busy}
        onClick={handleRetry}
        className="rounded-xl bg-amber-600 px-4 py-2 text-xs font-medium text-white transition hover:bg-amber-700 disabled:opacity-60"
      >
        {busy ? "রিসেট হচ্ছে..." : "↻ আবার চেষ্টা করুন (Retry)"}
      </button>
      {feedback && (
        <p
          role="status"
          className={`text-xs ${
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
