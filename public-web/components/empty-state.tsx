import { Send } from "lucide-react";

export const CHANNEL_URL = "https://t.me/Admission_Info_Lagbe";

export function EmptyState({
  title,
  body,
  loadError,
  titleAs: Title = "p",
}: {
  title: string;
  body: string;
  /** Marks a data-load failure; the service worker never caches pages containing it. */
  loadError?: boolean;
  /** Page-level states (404, error) use "h1" so the page still has one. */
  titleAs?: "p" | "h1";
}) {
  return (
    <div className="border-y border-rule py-6" {...(loadError ? { "data-load-error": "true" } : {})}>
      <Title className="text-lg font-semibold">{title}</Title>
      <p className="mt-1 text-muted">{body}</p>
      <a
        href={CHANNEL_URL}
        target="_blank"
        rel="noopener noreferrer"
        className="mt-3 inline-flex min-h-11 items-center gap-2 font-semibold text-brand underline underline-offset-4"
      >
        <Send size={18} aria-hidden="true" />
        টেলিগ্রাম চ্যানেলে দেখুন
      </a>
    </div>
  );
}

export function LoadError() {
  return (
    <EmptyState
      loadError
      title="তথ্য আনা যায়নি"
      body="এই মুহূর্তে তথ্য আনতে সমস্যা হচ্ছে। একটু পরে আবার চেষ্টা করুন, অথবা চ্যানেলে আপডেট দেখুন।"
    />
  );
}
