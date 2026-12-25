import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { PageHead } from "../bits";
import { PageGate } from "../page-gate";

export function ToolPage({ page, title, sub, children }: { page: string; title: string; sub: string; children: React.ReactNode }) {
  return (
    <PageGate page={page}>
      <Link href="/tools" className="link link-row">
        <ArrowLeft size={18} aria-hidden="true" />
        All tools
      </Link>
      <PageHead title={title} sub={sub} />
      <div className="stack">{children}</div>
    </PageGate>
  );
}
