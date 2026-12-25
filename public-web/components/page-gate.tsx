import Link from "next/link";
import { IfOn } from "./app-context";
import { EmptyState } from "./empty-state";

/** The page, or a short note when the admin switched it off. */
export function PageGate({ page, children }: { page: string; children: React.ReactNode }) {
  return (
    <IfOn
      part={page}
      fallback={
        <EmptyState titleAs="h1" title="এই পেজটা এখন বন্ধ আছে" body="কিছুদিন পরে আবার দেখো। বাকি সব আগের মতোই চলছে।">
          <Link href="/" className="btn btn-primary">
            Home
          </Link>
        </EmptyState>
      }
    >
      {children}
    </IfOn>
  );
}
