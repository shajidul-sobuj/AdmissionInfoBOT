import type {
  ChangeStatus,
  DocStatus,
  PostKind,
  PostPriority,
  PostStatus,
  RunStatus,
  VerificationState,
  WorkerName,
} from "./db-types";

const DHAKA_TZ = "Asia/Dhaka";

const dateTimeFormatter = new Intl.DateTimeFormat("bn-BD", {
  timeZone: DHAKA_TZ,
  year: "numeric",
  month: "short",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

const dateFormatter = new Intl.DateTimeFormat("bn-BD", {
  timeZone: DHAKA_TZ,
  year: "numeric",
  month: "short",
  day: "numeric",
});

const dhakaYmdFormatter = new Intl.DateTimeFormat("en-CA", {
  timeZone: DHAKA_TZ,
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

export function getDhakaTodayStartIso(now: Date = new Date()): string {
  const ymd = dhakaYmdFormatter.format(now); // YYYY-MM-DD in Asia/Dhaka
  return new Date(`${ymd}T00:00:00+06:00`).toISOString();
}

export function formatDateTimeBn(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return dateTimeFormatter.format(d);
}

export function formatDateBn(value: string | null | undefined): string {
  if (!value) return "—";
  const parsed =
    value.length === 10 ? new Date(`${value}T00:00:00+06:00`) : new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return dateFormatter.format(parsed);
}

export function formatTimeAgoBn(
  iso: string | null | undefined,
  now: Date = new Date(),
): string {
  if (!iso) return "কখনোই নয়";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";

  const diffSec = Math.max(0, Math.floor((now.getTime() - d.getTime()) / 1000));
  if (diffSec < 60) return "এইমাত্র";
  const mins = Math.floor(diffSec / 60);
  if (mins < 60) return `${mins} মিনিট আগে`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) {
    const remMins = mins % 60;
    return remMins > 0 ? `${hours} ঘণ্টা ${remMins} মি. আগে` : `${hours} ঘণ্টা আগে`;
  }
  const days = Math.floor(hours / 24);
  return `${days} দিন আগে`;
}

export function formatDuration(
  startedIso: string | null | undefined,
  finishedIso: string | null | undefined,
): string {
  if (!startedIso) return "—";
  if (!finishedIso) return "চলছে...";
  const start = new Date(startedIso).getTime();
  const end = new Date(finishedIso).getTime();
  if (Number.isNaN(start) || Number.isNaN(end)) return "—";
  const ms = Math.max(0, end - start);
  if (ms < 1000) return `${ms}ms`;
  const secs = ms / 1000;
  if (secs < 60) return `${secs.toFixed(1)}s`;
  const mins = Math.floor(secs / 60);
  const rem = Math.round(secs % 60);
  return `${mins}m ${rem}s`;
}

export function safeExternalUrl(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    const parsed = new URL(url.trim());
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return parsed.toString();
    }
    return null;
  } catch {
    return null;
  }
}

export function parsePageParam(raw: string | string[] | undefined): number {
  const val = Array.isArray(raw) ? raw[0] : raw;
  const n = Number.parseInt(val ?? "1", 10);
  return Number.isFinite(n) && n >= 1 ? n : 1;
}

export function firstParam(
  raw: string | string[] | undefined,
): string | undefined {
  return Array.isArray(raw) ? raw[0] : raw;
}

export const WORKER_LABELS: Record<WorkerName, string> = {
  health: "স্বাস্থ্য পরীক্ষক (Health)",
  collector: "সংগ্রাহক (Collector)",
  analyst: "বিশ্লেষক (Analyst)",
  editor: "সম্পাদক (Editor)",
  reminder: "রিমাইন্ডার (Reminder)",
  publisher: "প্রকাশক (Publisher)",
  cleanup: "পরিচ্ছন্নতা (Cleanup)",
};

export const RUN_STATUS_LABELS: Record<RunStatus, string> = {
  running: "চলছে (running)",
  success: "সফল (success)",
  partial: "আংশিক (partial)",
  failed: "ব্যর্থ (failed)",
  skipped: "বন্ধ ছিল (skipped)",
};

export const POST_STATUS_LABELS: Record<PostStatus, string> = {
  pending_approval: "অপেক্ষমাণ (Pending)",
  scheduled: "শিডিউলড (Scheduled)",
  sending: "পাঠানো হচ্ছে (Sending)",
  posted: "পোস্ট হয়েছে (Posted)",
  rejected: "বাতিল (Rejected)",
  failed: "ব্যর্থ (Failed)",
  expired: "মেয়াদোত্তীর্ণ (Expired)",
};

export const POST_KIND_LABELS: Record<PostKind, string> = {
  new_notice: "নতুন নোটিশ",
  date_change: "তারিখ পরিবর্তন",
  correction: "সংশোধনী",
  reminder: "রিমাইন্ডার",
  digest: "ডেইলি ডাইজেস্ট",
  manual: "ম্যানুয়াল",
  alert: "অ্যালার্ট",
  extra: "মোটিভেশন ও টিপস",
};

export const POST_PRIORITY_LABELS: Record<PostPriority, string> = {
  urgent: "জরুরি (Urgent)",
  normal: "সাধারণ (Normal)",
  low: "কম (Low)",
};

export const DOC_STATUS_LABELS: Record<DocStatus, string> = {
  new: "নতুন (new)",
  fetched: "সংগৃহীত (fetched)",
  analyzed: "বিশ্লেষিত (analyzed)",
  irrelevant: "অপ্রাসঙ্গিক (irrelevant)",
  needs_review: "রিভিউ দরকার (needs_review)",
  error: "ত্রুটি (error)",
};

export const CHANGE_STATUS_LABELS: Record<ChangeStatus, string> = {
  pending: "অপেক্ষমাণ (Pending)",
  applied: "প্রয়োগকৃত (Applied)",
  rejected: "বাতিল (Rejected)",
};

export const VERIFICATION_LABELS: Record<VerificationState, string> = {
  unverified: "অযাচাইকৃত",
  official: "অফিসিয়াল",
  admin_approved: "অ্যাডমিন অনুমোদিত",
};

export const EVENT_TYPE_LABELS: Record<string, string> = {
  application_start: "আবেদন শুরু",
  application_deadline: "আবেদনের শেষ তারিখ",
  registration: "নিবন্ধন",
  admit_card: "প্রবেশপত্র",
  exam: "ভর্তি পরীক্ষা",
  seat_plan: "আসন বিন্যাস",
  result: "ফলাফল",
  merit_list: "মেধা তালিকা",
  waiting_list: "অপেক্ষমাণ তালিকা",
  other: "অন্যান্য",
};
