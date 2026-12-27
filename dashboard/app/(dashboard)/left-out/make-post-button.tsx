"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { requestPostText } from "@/lib/format";
import { createClient } from "@/lib/supabase/client";

/** Asks the bot to write a post about a notice it left out. The post then waits for approval. */
export function MakePostButton({ documentId }: { documentId: number }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  async function request() {
    setBusy(true);
    const { data, error } = await createClient().rpc("admin_request_post", { p_id: documentId });
    setFailed(Boolean(error));
    setFeedback(error ? `পাঠানো যায়নি, আবার চাপ দিন। (${error.message})` : requestPostText(String(data)));
    setBusy(false);
    if (!error) router.refresh();
  }

  if (feedback && !failed) {
    return (
      <p role="status" className="max-w-52 text-xs text-zinc-700 dark:text-zinc-300">
        {feedback}
      </p>
    );
  }
  return (
    <div className="space-y-1.5">
      <button
        type="button"
        disabled={busy}
        onClick={request}
        className="min-h-9 rounded-xl bg-zinc-900 px-3 py-2 text-xs font-medium whitespace-nowrap text-white transition hover:bg-zinc-700 disabled:opacity-60 dark:bg-zinc-100 dark:text-zinc-950 dark:hover:bg-zinc-300"
      >
        {busy ? "পাঠানো হচ্ছে..." : "পোস্ট বানান (Make post)"}
      </button>
      {failed && (
        <p role="alert" className="max-w-52 text-xs text-red-700 dark:text-red-300">
          {feedback}
        </p>
      )}
    </div>
  );
}
