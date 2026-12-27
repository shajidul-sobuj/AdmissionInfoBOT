import Link from "next/link";
import {
  dropReasonText,
  formatDateTimeBn,
  readingFailed,
  requestedPostText,
  type LeftOutRow,
} from "@/lib/format";
import { MakePostButton } from "./make-post-button";

export function LeftOutList({ rows }: { rows: LeftOutRow[] }) {
  return (
    <ul className="divide-y divide-zinc-200 rounded-2xl border border-zinc-200 bg-white dark:divide-zinc-800 dark:border-zinc-800 dark:bg-zinc-900">
      {rows.map((row) => (
        <li key={row.id} className="flex flex-col gap-3 p-4 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0">
            {/^https?:\/\//i.test(row.url) ? (
              <a
                href={row.url}
                target="_blank"
                rel="noopener noreferrer"
                className="font-medium break-words text-zinc-950 underline decoration-zinc-300 underline-offset-4 hover:decoration-zinc-950 dark:text-zinc-50 dark:decoration-zinc-600"
              >
                {row.title}
              </a>
            ) : (
              <span className="font-medium break-words text-zinc-950 dark:text-zinc-50">{row.title}</span>
            )}
            <p className="mt-1.5 text-xs text-zinc-600 dark:text-zinc-400">
              {row.sources?.name ?? "সোর্স নেই"}, {formatDateTimeBn(row.published_at ?? row.created_at)}
            </p>
            {!row.requested_at && (
              <p className="mt-0.5 text-xs text-zinc-600 dark:text-zinc-400">
                কেন বাদ: {dropReasonText(row.error)}
              </p>
            )}
            <Link
              href={`/documents/${row.id}`}
              className="mt-1 inline-block text-xs text-sky-700 underline underline-offset-2 dark:text-sky-400"
            >
              বট যা পড়েছে (Details)
            </Link>
          </div>
          <div className="shrink-0 space-y-2">
            {row.requested_at && (
              <p className="max-w-52 text-xs text-zinc-700 dark:text-zinc-300">
                {requestedPostText(row)}
                {row.post && (
                  <Link href={`/posts?id=${row.post.id}`} className="ml-1 text-sky-700 underline dark:text-sky-400">
                    পোস্ট #{row.post.id}
                  </Link>
                )}
              </p>
            )}
            {(row.status === "irrelevant" || readingFailed(row)) && <MakePostButton documentId={row.id} />}
          </div>
        </li>
      ))}
    </ul>
  );
}
