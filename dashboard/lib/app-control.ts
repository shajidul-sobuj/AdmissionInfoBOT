/** Notices, ads and settings of the public web app. The same limits are CHECKs in migration 0007. */

export type NoticeRow = {
  id: number;
  kind: "notice" | "ad";
  place: "popup" | "heading";
  title: string;
  body: string | null;
  link_url: string | null;
  link_label: string | null;
  image_url: string | null;
  repeat: "once" | "daily";
  active: boolean;
  starts_at: string;
  ends_at: string | null;
  created_at: string;
};

/** Form state as the inputs give it; times are "YYYY-MM-DDTHH:mm" in Dhaka. */
export type NoticeForm = {
  kind: NoticeRow["kind"];
  place: NoticeRow["place"];
  title: string;
  body: string;
  link_url: string;
  link_label: string;
  image_url: string;
  repeat: NoticeRow["repeat"];
  active: boolean;
  starts_at: string;
  ends_at: string;
};

type Result<T> = { ok: true; row: T } | { ok: false; error: string };

export const KIND_LABELS = { notice: "নোটিশ", ad: "বিজ্ঞাপন" } as const;
export const PLACE_LABELS = { popup: "পপআপ", heading: "পেজের উপরে" } as const;
export const IMAGE_BUCKET = "app-images";
export const IMAGE_TYPES = ["image/png", "image/jpeg", "image/webp", "image/gif"];
export const IMAGE_MAX_BYTES = 2 * 1024 * 1024;

const text = (v: string) => v.trim() || null;
const DHAKA_MS = 6 * 3600_000; // UTC+6, no daylight saving
const toInput = (iso: string) => new Date(Date.parse(iso) + DHAKA_MS).toISOString().slice(0, 16);
const fromInput = (v: string) => new Date(`${v}:00+06:00`);

/** A full web address; "t.me/x" gets https. Null when it is not one. */
function webUrl(raw: string): string | null {
  const v = raw.trim();
  if (!v || /\s/.test(v) || v.startsWith("/")) return null;
  try {
    const url = new URL(/^[a-z][a-z\d+.-]*:/i.test(v) ? v : `https://${v}`);
    return (url.protocol === "https:" || url.protocol === "http:") && url.hostname.includes(".") ? url.toString() : null;
  } catch {
    return null;
  }
}

const linkUrl = (v: string) => (/^\/(?![/\\])\S*$/.test(v) ? v : webUrl(v));

export function emptyNoticeForm(now: Date): NoticeForm {
  return {
    kind: "notice",
    place: "popup",
    title: "",
    body: "",
    link_url: "",
    link_label: "",
    image_url: "",
    repeat: "once",
    active: true,
    starts_at: toInput(now.toISOString()),
    ends_at: "",
  };
}

export function noticeToForm(n: NoticeRow): NoticeForm {
  return {
    kind: n.kind,
    place: n.place,
    title: n.title,
    body: n.body ?? "",
    link_url: n.link_url ?? "",
    link_label: n.link_label ?? "",
    image_url: n.image_url ?? "",
    repeat: n.repeat,
    active: n.active,
    starts_at: toInput(n.starts_at),
    ends_at: n.ends_at ? toInput(n.ends_at) : "",
  };
}

export function buildNotice(form: NoticeForm, now: Date) {
  const fail = (error: string) => ({ ok: false as const, error });
  const title = form.title.trim();
  if (!title || [...title].length > 120) return fail("শিরোনাম দিন, সর্বোচ্চ ১২০ অক্ষর।");
  if ([...form.body.trim()].length > 1000) return fail("বিস্তারিত সর্বোচ্চ ১০০০ অক্ষর।");
  const link = form.link_url.trim();
  const link_url = link ? linkUrl(link) : null;
  if (link && !link_url) return fail("লিংক ঠিক নেই। https:// দিয়ে শুরু লিংক, অথবা অ্যাপের পেজ যেমন /timeline দিন।");
  const image = form.image_url.trim();
  if (image && !webUrl(image)?.startsWith("https://")) return fail("ছবির লিংক https:// দিয়ে শুরু হতে হবে।");
  const starts = form.starts_at ? fromInput(form.starts_at) : now;
  const ends = form.ends_at ? fromInput(form.ends_at) : null;
  if ([starts, ends].some((d) => d && Number.isNaN(d.getTime()))) return fail("তারিখ বা সময় ঠিক নেই, সাল দেখে আবার দিন।");
  if (ends && ends <= starts) return fail("শেষ হওয়ার সময় শুরুর পরে হতে হবে।");
  return {
    ok: true as const,
    row: {
      kind: form.kind,
      place: form.place,
      title,
      body: text(form.body),
      link_url,
      link_label: text(form.link_label),
      image_url: image ? webUrl(image) : null,
      repeat: form.repeat,
      active: form.active,
      starts_at: starts.toISOString(),
      ends_at: ends?.toISOString() ?? null,
      updated_at: now.toISOString(),
    },
  };
}

export type NoticeStatus = "live" | "scheduled" | "ended" | "off";

export function noticeStatus(n: Pick<NoticeRow, "active" | "starts_at" | "ends_at">, now: Date): NoticeStatus {
  if (n.ends_at && new Date(n.ends_at) <= now) return "ended";
  if (!n.active) return "off";
  return new Date(n.starts_at) > now ? "scheduled" : "live";
}

/** Parts of the public app that can be switched off. The keys are read by public-web/lib/app-config.ts. */
export const SWITCHES = [
  {
    title: "হোম পেজের অংশ",
    items: [
      { key: "home:exams", label: "সামনের পরীক্ষা (Upcoming exams)" },
      { key: "home:open", label: "আবেদন চলছে (Applications open)" },
      { key: "home:updates", label: "সর্বশেষ আপডেট (Latest updates)" },
      { key: "home:tools", label: "টুলস (Tools)" },
    ],
  },
  {
    title: "টুলস ও পেজ",
    items: [
      { key: "/tools/syllabus", label: "Study planner" },
      { key: "/tools/timer", label: "Focus timer" },
      { key: "/tools/merit", label: "Merit score" },
      { key: "/tools/marks", label: "Negative marking" },
      { key: "/tools/photo", label: "Photo resize" },
      { key: "/tools/documents", label: "Document checklist" },
      { key: "/compare", label: "Compare" },
      { key: "/circulars", label: "Circulars" },
    ],
  },
];
const KEYS = SWITCHES.flatMap((g) => g.items.map((i) => i.key));

export type AppConfig = {
  maintenance: boolean;
  maintenance_text: string;
  hero_title: string;
  hero_text: string;
  channel_url: string;
  email: string;
  hidden: string[];
};

export function configToForm(raw: unknown): AppConfig {
  const r = (raw && typeof raw === "object" ? raw : {}) as Record<string, unknown>;
  const str = (k: string) => (typeof r[k] === "string" ? (r[k] as string) : "");
  return {
    maintenance: r.maintenance === true,
    maintenance_text: str("maintenance_text"),
    hero_title: str("hero_title"),
    hero_text: str("hero_text"),
    channel_url: str("channel_url"),
    email: str("email"),
    hidden: Array.isArray(r.hidden) ? KEYS.filter((k) => (r.hidden as unknown[]).includes(k)) : [],
  };
}

export function buildConfig(form: AppConfig): Result<AppConfig> {
  const channel = form.channel_url.trim();
  const channel_url = channel ? webUrl(channel) : "";
  if (channel_url === null) return { ok: false, error: "চ্যানেলের লিংক ঠিক নেই, যেমন https://t.me/Admission_Info_Lagbe" };
  const email = form.email.trim();
  if (email && !/^[^\s@?&]+@[^\s@?&]+\.[^\s@?&]+$/.test(email)) return { ok: false, error: "ইমেইল ঠিক নেই।" };
  return {
    ok: true,
    row: {
      ...form,
      maintenance_text: form.maintenance_text.trim(),
      hero_title: form.hero_title.trim(),
      hero_text: form.hero_text.trim(),
      channel_url,
      email,
    },
  };
}

/** The table or function is not there until migration 0007 has run. */
export function appDbError(error: { code?: string; message: string }): string {
  if (["PGRST202", "PGRST205", "42P01"].includes(error.code ?? "")) return "ডেটাবেজ এখনো তৈরি নয়। আগে ডেটাবেজ মাইগ্রেশন চালাতে হবে।";
  return `কাজটা হয়নি: ${error.message}`;
}
