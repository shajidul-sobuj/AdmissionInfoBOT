import { safeExternalUrl } from "./timeline";

/** What the admin set for this site in the dashboard ("Public app" page). */
export type App = {
  maintenance: boolean;
  maintenanceText: string;
  /** Empty: Home writes its own heading and text. */
  heroTitle: string;
  heroText: string;
  channelUrl: string;
  email: string;
  /** Switched-off parts: page paths and "home:exams", "home:open", "home:updates", "home:tools". */
  hidden: string[];
};

export const DEFAULT_APP: App = {
  maintenance: false,
  maintenanceText: "",
  heroTitle: "",
  heroText: "",
  channelUrl: "https://t.me/Admission_Info_Lagbe",
  email: "admissioninfolagbe@gmail.com",
  hidden: [],
};

const record = (raw: unknown) => (raw && typeof raw === "object" ? raw : {}) as Record<string, unknown>;
const str = (v: unknown) => (typeof v === "string" ? v.trim() : "");

export function parseApp(raw: unknown): App {
  const r = record(raw);
  return {
    maintenance: r.maintenance === true,
    maintenanceText: str(r.maintenance_text),
    heroTitle: str(r.hero_title),
    heroText: str(r.hero_text),
    channelUrl: safeExternalUrl(str(r.channel_url)) ?? DEFAULT_APP.channelUrl,
    email: str(r.email) || DEFAULT_APP.email,
    hidden: Array.isArray(r.hidden) ? r.hidden.filter((h) => typeof h === "string") : [],
  };
}

/** A notice or ad from the admin. */
export type Notice = {
  id: number;
  ad: boolean;
  place: "popup" | "heading";
  title: string;
  body: string | null;
  href: string | null;
  linkLabel: string | null;
  image: string | null;
  /** Shown again the next day after it was closed. */
  daily: boolean;
  starts: string;
  ends: string | null;
};

/** A web link or a page of this site; anything else is null. */
export const safeHref = (url: string | null) => (url && /^\/(?![/\\])/.test(url) ? url : safeExternalUrl(url));

export function parseNotices(raw: unknown): Notice[] {
  return (Array.isArray(raw) ? raw : []).flatMap((row) => {
    const r = record(row);
    if (typeof r.id !== "number" || !str(r.title) || (r.place !== "popup" && r.place !== "heading")) return [];
    return {
      id: r.id,
      ad: r.kind === "ad",
      place: r.place,
      title: str(r.title),
      body: str(r.body) || null,
      href: safeHref(str(r.link_url)),
      linkLabel: str(r.link_label) || null,
      image: safeExternalUrl(str(r.image_url)),
      daily: r.repeat === "daily",
      starts: str(r.starts_at),
      ends: str(r.ends_at) || null,
    };
  });
}

/** Notice id to the day it was closed (or, for a popup, shown). */
export type Seen = Record<string, string>;

/** Checked in the browser too: the page may be an older or offline copy. */
function due(n: Notice, seen: Seen, today: string, now: number) {
  if (Date.parse(n.starts) > now || (n.ends && Date.parse(n.ends) <= now)) return false;
  return n.daily ? seen[n.id] !== today : !(n.id in seen);
}

export const headingNotices = (all: Notice[], seen: Seen, today: string, now: number) =>
  all.filter((n) => n.place === "heading" && due(n, seen, today, now)).slice(0, 3);

export const nextPopup = (all: Notice[], seen: Seen, today: string, now: number) =>
  all.find((n) => n.place === "popup" && due(n, seen, today, now)) ?? null;
