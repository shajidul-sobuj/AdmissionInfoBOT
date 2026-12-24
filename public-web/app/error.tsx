"use client";

import { useEffect } from "react";
import { EmptyState } from "@/components/empty-state";

export default function ErrorPage({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);
  return (
    <main>
      <EmptyState
        titleAs="h1"
        loadError
        title="তথ্য আনতে সমস্যা হয়েছে, একটু পরে আবার চেষ্টা করুন"
        body="পেজটি দেখানো যায়নি। আবার চেষ্টা করুন, অথবা চ্যানেলে আপডেট দেখুন।"
      />
      <button
        type="button"
        onClick={() => retry()}
        className="mt-3 min-h-11 rounded border border-rule px-4 font-semibold"
      >
        আবার চেষ্টা করুন
      </button>
    </main>
  );
}
