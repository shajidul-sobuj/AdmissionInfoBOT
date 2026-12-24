import Link from "next/link";
import { EmptyState } from "@/components/empty-state";

export default function NotFound() {
  return (
    <main>
      <EmptyState
        titleAs="h1"
        title="পেজটি পাওয়া যায়নি"
        body="লিংকটি ভুল হতে পারে, অথবা পেজটি সরানো হয়েছে।"
      />
      <Link
        href="/"
        className="mt-3 inline-flex min-h-11 items-center font-semibold text-brand underline underline-offset-4"
      >
        হোমে ফিরে যান
      </Link>
    </main>
  );
}
