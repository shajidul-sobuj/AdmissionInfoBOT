"use client";

import { useEffect } from "react";
import { EmptyState } from "@/components/empty-state";

export default function ErrorPage({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);
  return (
    <>
      <EmptyState
        titleAs="h1"
        loadError
        title="পেজটা দেখানো গেল না"
        body="একটু পরে আবার চেষ্টা করো। জরুরি হলে চ্যানেলে দেখে নাও।"
      />
      <button
        type="button"
        onClick={() => retry()}
        className="btn btn-primary mt-3"
      >
        আবার চেষ্টা করো
      </button>
    </>
  );
}
