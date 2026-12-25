import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { PageHead } from "../bits";

export function ToolPage({ title, sub, children }: { title: string; sub: string; children: React.ReactNode }) {
  return (
    <>
      <Link href="/tools" className="link link-row">
        <ArrowLeft size={18} aria-hidden="true" />
        All tools
      </Link>
      <PageHead title={title} sub={sub} />
      <div className="stack">{children}</div>
    </>
  );
}
