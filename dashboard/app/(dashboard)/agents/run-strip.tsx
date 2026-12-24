import type { WorkerRunRow } from "@/lib/db-types";
import { formatDateTimeBn, RUN_STATUS_LABELS } from "@/lib/format";

const COLORS: Record<string, string> = {
  success: "bg-emerald-500",
  partial: "bg-amber-500",
  failed: "bg-red-500",
  skipped: "bg-zinc-300 dark:bg-zinc-600",
  running: "bg-sky-500",
};

/** Last-24h run history, oldest → newest. Colour plus a text summary for screen readers. */
export function RunStrip({ runs, now }: { runs: WorkerRunRow[]; now: Date }) {
  const since = now.getTime() - 24 * 3600_000;
  const recent = runs.filter((r) => new Date(r.started_at).getTime() >= since).slice(0, 48).reverse();
  const failed = recent.filter((r) => r.status === "failed").length;
  if (recent.length === 0) {
    return <p className="text-xs text-zinc-500 dark:text-zinc-400">গত ২৪ ঘণ্টায় কোনো রান নেই</p>;
  }
  return (
    <div>
      <div className="flex h-4 items-end gap-0.5" aria-hidden="true">
        {recent.map((r) => (
          <span
            key={r.id}
            title={`${formatDateTimeBn(r.started_at)} — ${RUN_STATUS_LABELS[r.status] ?? r.status}`}
            className={`h-full flex-1 rounded-sm ${COLORS[r.status] ?? "bg-zinc-400"}`}
          />
        ))}
      </div>
      <p className="sr-only">
        গত ২৪ ঘণ্টায় {recent.length}টি রান, তার মধ্যে {failed}টি ব্যর্থ।
      </p>
    </div>
  );
}
