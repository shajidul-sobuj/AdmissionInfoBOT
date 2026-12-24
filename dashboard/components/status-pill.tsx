import { CircleCheck, CircleHelp, CirclePause, CircleX, Hourglass, TriangleAlert } from "lucide-react";
import type { AgentStatus } from "@/lib/agents";
import { STATUS_LABELS } from "@/lib/agents";

const STYLES: Record<AgentStatus, { cls: string; Icon: typeof CircleCheck }> = {
  ok: {
    cls: "bg-emerald-50 text-emerald-800 ring-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:ring-emerald-900",
    Icon: CircleCheck,
  },
  degraded: {
    cls: "bg-amber-50 text-amber-800 ring-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:ring-amber-900",
    Icon: TriangleAlert,
  },
  down: {
    cls: "bg-red-50 text-red-800 ring-red-200 dark:bg-red-950/60 dark:text-red-300 dark:ring-red-900",
    Icon: CircleX,
  },
  unknown: {
    cls: "bg-zinc-100 text-zinc-700 ring-zinc-200 dark:bg-zinc-800 dark:text-zinc-300 dark:ring-zinc-700",
    Icon: CircleHelp,
  },
  quota: {
    cls: "bg-sky-50 text-sky-800 ring-sky-200 dark:bg-sky-950/60 dark:text-sky-300 dark:ring-sky-900",
    Icon: Hourglass,
  },
  off: {
    cls: "bg-zinc-100 text-zinc-700 ring-zinc-300 dark:bg-zinc-800 dark:text-zinc-300 dark:ring-zinc-600",
    Icon: CirclePause,
  },
};

/** Status shown as icon + text + color, so it never relies on color alone. */
export function StatusPill({ status, labelBn }: { status: AgentStatus; labelBn?: string }) {
  const { cls, Icon } = STYLES[status];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ring-1 ring-inset ${cls}`}
    >
      <Icon className="size-3.5 shrink-0" aria-hidden="true" />
      {labelBn ?? STATUS_LABELS[status]}
    </span>
  );
}
