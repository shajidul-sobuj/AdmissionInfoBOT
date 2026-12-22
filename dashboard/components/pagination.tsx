import Link from "next/link";
import { PAGE_SIZE } from "@/lib/db-types";

type PaginationProps = {
  basePath: string;
  page: number;
  totalCount: number;
  pageSize?: number;
  params?: Record<string, string | undefined>;
};

function buildHref(
  basePath: string,
  page: number,
  params?: Record<string, string | undefined>,
): string {
  const sp = new URLSearchParams();
  if (params) {
    for (const [k, v] of Object.entries(params)) {
      if (v) sp.set(k, v);
    }
  }
  if (page > 1) {
    sp.set("page", String(page));
  }
  const qs = sp.toString();
  return qs ? `${basePath}?${qs}` : basePath;
}

export function Pagination({
  basePath,
  page,
  totalCount,
  pageSize = PAGE_SIZE,
  params,
}: PaginationProps) {
  const totalPages = Math.max(1, Math.ceil(totalCount / pageSize));
  const from = totalCount === 0 ? 0 : (page - 1) * pageSize + 1;
  const to = Math.min(totalCount, page * pageSize);

  return (
    <div className="flex flex-col gap-3 border-t border-zinc-200 pt-4 text-sm sm:flex-row sm:items-center sm:justify-between dark:border-zinc-800">
      <p className="text-zinc-600 dark:text-zinc-400">
        মোট <span className="font-medium text-zinc-900 dark:text-zinc-100">{totalCount}</span>টির
        মধ্যে <span className="font-medium text-zinc-900 dark:text-zinc-100">{from}–{to}</span> দেখানো হচ্ছে
        {" · "}পৃষ্ঠা {page} / {totalPages}
      </p>

      <div className="flex items-center gap-2">
        {page > 1 ? (
          <Link
            href={buildHref(basePath, page - 1, params)}
            className="rounded-lg border border-zinc-300 bg-white px-3 py-1.5 text-sm font-medium text-zinc-800 transition hover:bg-zinc-50 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:bg-zinc-800"
          >
            ← আগের পৃষ্ঠা
          </Link>
        ) : (
          <span className="rounded-lg border border-zinc-200 px-3 py-1.5 text-sm text-zinc-400 dark:border-zinc-800 dark:text-zinc-600">
            ← আগের পৃষ্ঠা
          </span>
        )}

        {page < totalPages ? (
          <Link
            href={buildHref(basePath, page + 1, params)}
            className="rounded-lg border border-zinc-300 bg-white px-3 py-1.5 text-sm font-medium text-zinc-800 transition hover:bg-zinc-50 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:bg-zinc-800"
          >
            পরের পৃষ্ঠা →
          </Link>
        ) : (
          <span className="rounded-lg border border-zinc-200 px-3 py-1.5 text-sm text-zinc-400 dark:border-zinc-800 dark:text-zinc-600">
            পরের পৃষ্ঠা →
          </span>
        )}
      </div>
    </div>
  );
}
