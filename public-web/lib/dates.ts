export type EventStatus = "running" | "last_day" | "today" | "upcoming" | "past";

export const STATUS_LABELS: Record<EventStatus, string> = {
  running: "চলছে",
  last_day: "শেষ দিন",
  today: "আজ",
  upcoming: "আসন্ন",
  past: "শেষ",
};

export const MONTHS_FULL = [
  "জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন",
  "জুলাই", "আগস্ট", "সেপ্টেম্বর", "অক্টোবর", "নভেম্বর", "ডিসেম্বর",
];
const MONTHS_SHORT = [
  "জানু", "ফেব্রু", "মার্চ", "এপ্রিল", "মে", "জুন",
  "জুলাই", "আগস্ট", "সেপ্টে", "অক্টো", "নভে", "ডিসে",
];
const WEEKDAYS = [
  "রবিবার", "সোমবার", "মঙ্গলবার", "বুধবার",
  "বৃহস্পতিবার", "শুক্রবার", "শনিবার",
];
const BN_DIGITS = "০১২৩৪৫৬৭৮৯";

const dhakaFormat = new Intl.DateTimeFormat("en-CA", {
  timeZone: "Asia/Dhaka",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

/** Today's calendar date in Asia/Dhaka as "YYYY-MM-DD". */
export function dhakaToday(now: Date): string {
  return dhakaFormat.format(now);
}

export function bnDigits(s: string | number): string {
  return String(s).replace(/\d/g, (d) => BN_DIGITS[Number(d)]);
}

function parseIso(iso: string): { y: number; m: number; d: number; utc: number } {
  const [y, m, d] = iso.split("-").map(Number);
  return { y, m, d, utc: Date.UTC(y, m - 1, d) };
}

export function formatDayBn(iso: string): {
  day: string;
  month: string;
  weekday: string;
  full: string;
} {
  const { y, m, d, utc } = parseIso(iso);
  const day = bnDigits(d);
  return {
    day,
    month: MONTHS_SHORT[m - 1],
    weekday: WEEKDAYS[new Date(utc).getUTCDay()],
    full: `${day} ${MONTHS_FULL[m - 1]} ${bnDigits(y)}`,
  };
}

/** Status of an event relative to `today` (all "YYYY-MM-DD", compared lexically). */
export function eventStatus(
  date: string,
  endDate: string | null,
  today: string,
): EventStatus {
  const end = endDate ?? date;
  if (end < today) return "past";
  if (date > today) return "upcoming";
  if (endDate === null || endDate === date) return "today";
  return end === today ? "last_day" : "running";
}

/** Whole calendar days from `today` to `date` (negative if in the past). */
export function daysUntil(date: string, today: string): number {
  return Math.round((parseIso(date).utc - parseIso(today).utc) / 86_400_000);
}

/** Dhaka calendar date ("YYYY-MM-DD") of a timestamptz string; null if absent/invalid. */
export function dhakaDateOf(ts: string | null | undefined): string | null {
  if (!ts) return null;
  const d = new Date(ts);
  return Number.isNaN(d.getTime()) ? null : dhakaFormat.format(d);
}

const TIME = /(\d{1,2}):(\d{2})\s*(am|pm)/i;

/** 24-hour [hour, minute] of a "11:00 am" match, or null when it is not a real time. */
function readTime(m: RegExpMatchArray | null): [number, number] | null {
  if (!m) return null;
  const h = Number(m[1]);
  const min = Number(m[2]);
  if (h < 1 || h > 12 || min > 59) return null;
  return [(h % 12) + (m[3].toLowerCase() === "pm" ? 12 : 0), min];
}

/** Start of an exam in epoch ms, from the first time in `timeText` (Dhaka time, UTC+6 all year). */
export function examStartMs(date: string, timeText: string | null): number | null {
  const t = readTime(timeText?.match(TIME) ?? null);
  return t ? parseIso(date).utc + ((t[0] - 6) * 60 + t[1]) * 60_000 : null;
}

/** "11:00 am" -> "সকাল ১১:০০"; text that is not a time stays as it is. */
export function formatTimeBn(timeText: string | null): string | null {
  if (!timeText) return null;
  return timeText.replace(new RegExp(TIME, "gi"), (s) => {
    const t = readTime(s.match(TIME));
    if (!t) return s;
    const part =
      t[0] < 4 ? "রাত" : t[0] < 12 ? "সকাল" : t[0] < 15 ? "দুপুর" : t[0] < 18 ? "বিকাল" : t[0] < 20 ? "সন্ধ্যা" : "রাত";
    return `${part} ${bnDigits(t[0] % 12 || 12)}:${bnDigits(String(t[1]).padStart(2, "0"))}`;
  });
}

/** One day, or "১০ জানুয়ারি ২০২৭ থেকে ১৩ জানুয়ারি ২০২৭" for a range. */
export function rangeBn(date: string, end: string | null): string {
  const first = formatDayBn(date).full;
  return end && end !== date ? `${first} থেকে ${formatDayBn(end).full}` : first;
}
