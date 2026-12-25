import Link from "next/link";
import { EmptyState } from "@/components/empty-state";

export default function NotFound() {
  return (
    <EmptyState titleAs="h1" title="পেজটি পাওয়া যায়নি" body="লিংকটি ভুল, অথবা পেজটি সরানো হয়েছে।">
      <Link href="/" className="btn btn-primary">
        Go home
      </Link>
      <Link href="/universities" className="btn">
        All universities
      </Link>
    </EmptyState>
  );
}
