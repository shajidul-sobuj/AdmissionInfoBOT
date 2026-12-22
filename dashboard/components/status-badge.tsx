import type { ReactNode } from "react";

type BadgeTone =
  | "neutral"
  | "success"
  | "warning"
  | "danger"
  | "info"
  | "purple";

const TONE_CLASSES: Record<BadgeTone, string> = {
  neutral:
    "bg-zinc-100 text-zinc-700 ring-zinc-200 dark:bg-zinc-800 dark:text-zinc-300 dark:ring-zinc-700",
  success:
    "bg-emerald-50 text-emerald-800 ring-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:ring-emerald-900",
  warning:
    "bg-amber-50 text-amber-800 ring-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:ring-amber-900",
  danger:
    "bg-red-50 text-red-800 ring-red-200 dark:bg-red-950/60 dark:text-red-300 dark:ring-red-900",
  info: "bg-sky-50 text-sky-800 ring-sky-200 dark:bg-sky-950/60 dark:text-sky-300 dark:ring-sky-900",
  purple:
    "bg-violet-50 text-violet-800 ring-violet-200 dark:bg-violet-950/60 dark:text-violet-300 dark:ring-violet-900",
};

export function Badge({
  tone = "neutral",
  children,
}: {
  tone?: BadgeTone;
  children: ReactNode;
}) {
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${TONE_CLASSES[tone]}`}
    >
      {children}
    </span>
  );
}

export function runStatusTone(status: string): BadgeTone {
  switch (status) {
    case "success":
      return "success";
    case "partial":
      return "warning";
    case "failed":
      return "danger";
    case "running":
      return "info";
    default:
      return "neutral";
  }
}

export function postStatusTone(status: string): BadgeTone {
  switch (status) {
    case "posted":
      return "success";
    case "pending_approval":
      return "warning";
    case "scheduled":
    case "sending":
      return "info";
    case "failed":
      return "danger";
    case "rejected":
    case "expired":
    default:
      return "neutral";
  }
}

export function priorityTone(priority: string): BadgeTone {
  switch (priority) {
    case "urgent":
      return "danger";
    case "normal":
      return "warning";
    default:
      return "neutral";
  }
}

export function docStatusTone(status: string): BadgeTone {
  switch (status) {
    case "analyzed":
      return "success";
    case "needs_review":
      return "warning";
    case "error":
      return "danger";
    case "fetched":
    case "new":
      return "info";
    default:
      return "neutral";
  }
}

export function verificationTone(verification: string): BadgeTone {
  switch (verification) {
    case "admin_approved":
      return "purple";
    case "official":
      return "success";
    default:
      return "neutral";
  }
}
