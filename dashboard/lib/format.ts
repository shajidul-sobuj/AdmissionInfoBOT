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

/** Why a post waits for approval. The same words are in the bot (publish/publisher.py). */
const REASON_LABELS: Record<string, string> = {
  unknown_institution: "প্রতিষ্ঠান চেনা যায়নি",
  institution_mismatch: "নোটিশ অন্য প্রতিষ্ঠানের",
  session_not_active: "অন্য শিক্ষাবর্ষের নোটিশ",
  cycle_unknown: "এই শিক্ষাবর্ষের তথ্য এখনো নেই",
  mixed_letters: "বাংলার ভেতরে অন্য অক্ষর",
  stale_date: "তারিখ অনেক পুরোনো",
  date_too_far: "তারিখ অনেক দূরের",
  baseline: "পুরোনো নোটিশ",
  link_unverified: "লিংক অফিসিয়াল সাইটের না",
  link_conflict: "আগের লিংকের সাথে মেলে না",
  unverified_site: "সাইটের নিরাপত্তা সনদ যাচাই হয়নি",
  scanned_pdf: "স্ক্যান করা কাগজ, তারিখ মিলিয়ে দেখুন",
  unconfirmed_t2: "শুধু পত্রিকার খবর, অফিসিয়াল সাইটে মেলেনি",
  evidence_not_in_document: "AI যে লাইন দেখিয়েছে সেটা নোটিশে নেই",
  date_not_in_evidence: "তারিখটা নোটিশের লেখার সাথে মেলেনি",
  year_not_in_document: "নোটিশে সাল লেখা নেই",
  low_confidence: "AI নিশ্চিত না",
  admin_approved_conflict: "আপনার অনুমোদিত তারিখের সাথে মেলে না",
  date_conflict: "আগের তারিখের সাথে মেলে না",
  t2_date_conflict: "পত্রিকার তারিখ আগের তারিখের সাথে মেলে না",
  older_notice_conflict: "পুরোনো নোটিশে অন্য তারিখ",
  recency_unknown: "কোন নোটিশটা নতুন, বোঝা যায়নি",
  date_change_review: "তারিখ বদল, দেখে নিন",
  summary_unsafe: "লেখায় সন্দেহজনক লিংক বা নম্বর",
  profile_change_pending: "ফি বা যোগ্যতার বদল অপেক্ষায়",
  no_facts: "কোনো তারিখ পাওয়া যায়নি",
  paused: "বট থামানো ছিল",
  needs_review: "দেখে নিন",
  admin_requested: "আপনি বানাতে বলেছেন",
  audience_unknown: "কাদের জন্য নোটিশ, AI বলেনি",
};

export function reasonText(reason: string): string {
  return reason
    .split(", ")
    .map((code) => REASON_LABELS[code] ?? code)
    .join(", ");
}

/** Why the bot left a notice out (documents.error of an irrelevant notice). */
const DROP_LABELS: Record<string, string> = {
  "audience: postgraduate": "মাস্টার্স, পিএইচডি বা এ ধরনের ভর্তি",
  "audience: current_students": "ভর্তি হয়ে যাওয়া শিক্ষার্থীদের জন্য",
  "audience: other": "অনার্স ভর্তির নোটিশ না",
  "not an admission notice": "ভর্তির নোটিশ না",
  "title only": "শিরোনামে ভর্তির কথা নেই, তাই খুলে পড়া হয়নি",
  "menu label": "সাইটের মেনুর লেখা, নোটিশ না",
  "earlier session": "আগের শিক্ষাবর্ষের নোটিশ",
};

export function dropReasonText(error: string | null): string {
  return DROP_LABELS[error ?? ""] ?? error ?? "ভর্তির সাথে সম্পর্ক পাওয়া যায়নি";
}

/** A row of admin_left_out_page: a notice the bot left out, or one the admin asked a post for. */
export type LeftOutRow = {
  id: number;
  title: string;
  url: string;
  error: string | null;
  status: string;
  attempts: number;
  requested_at: string | null;
  published_at: string | null;
  created_at: string;
  sources: { name: string } | null;
  post: { id: number; status: string } | null;
};

const REQUEST_WAIT_MS = 3 * 60 * 60 * 1000;

/** The bot gave up on this notice; asking for a post starts it again. */
export function readingFailed(doc: { status: string; attempts: number }): boolean {
  return doc.status === "needs_review" || (doc.status === "error" && doc.attempts >= 3);
}

/** What happened to a post the admin asked for. */
export function requestedPostText(
  row: Pick<LeftOutRow, "status" | "attempts" | "post" | "requested_at">,
): string {
  if (row.post) return row.post.status === "pending_approval" ? "অনুমোদনের অপেক্ষায়:" : "পোস্ট বানানো হয়েছে:";
  if (readingFailed(row)) return "পোস্ট বানানো যায়নি, পাতাটা পড়া যাচ্ছে না।";
  if (row.requested_at && Date.now() - Date.parse(row.requested_at) > REQUEST_WAIT_MS)
    return "এখনো বানানো যায়নি, সাইটটা হয়তো খুলছে না। বট আবার চেষ্টা করবে।";
  return "পরের চেকে পোস্ট বানানো হবে।";
}

/** The answer of the request_post functions, in words. Also used by the Telegram webhook. */
export function requestPostText(status: string): string {
  if (status === "requested") return "ঠিক আছে। পরের চেকে পোস্ট বানিয়ে আপনার অনুমোদন চাইব।";
  if (status === "already") return "এটার পোস্ট আগেই চাওয়া হয়েছে।";
  if (status === "missing") return "নোটিশটা আর নেই।";
  return "বট এটা এখন বাদ রাখেনি, তাই আলাদা করে বানানোর দরকার নেই।";
}
