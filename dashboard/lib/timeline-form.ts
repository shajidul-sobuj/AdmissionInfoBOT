import type { TimelineEventRow } from "./db-types";
import { EVENT_TYPE_LABELS } from "./format";

/** Form state as the inputs give it; unit_id / document_id are "" for none. */
export type EventForm = {
  event_type: string;
  unit_id: string;
  date: string;
  end_date: string;
  time_text: string;
  display_bn: string;
  document_id: string;
};

export type EventRowInput = {
  cycle_id: number;
  unit_id: number | null;
  unit_key: number;
  event_type: string;
  date: string;
  end_date: string | null;
  time_text: string | null;
  display_bn: string | null;
  key_date: string;
  verification: "admin_approved";
  document_id: number | null;
  updated_at: string;
};

export type UnitRowInput = { cycle_id: number; code: string; name_bn: string | null; updated_at: string };

type Result<T> = { ok: true; row: T } | { ok: false; error: string };

const text = (v: string) => v.trim() || null;
const positiveId = (v: string) => {
  const n = Number(v);
  return v.trim() && Number.isInteger(n) && n > 0 ? n : null;
};

/**
 * Validates an event form and builds the row to save. unit_key and key_date mirror the bot's ORM hook
 * (unit_id ?? 0, date ?? NO_DATE) so the unique key and the bot's matching stay correct.
 */
export function buildEventRow(form: EventForm, cycleId: number, now: Date): Result<EventRowInput> {
  if (!Object.hasOwn(EVENT_TYPE_LABELS, form.event_type)) return { ok: false, error: "ইভেন্টের ধরন বেছে নিন।" };
  const date = form.date.trim();
  if (!date) return { ok: false, error: "তারিখ দিন।" };
  const endDate = form.end_date.trim() || null;
  if (endDate && endDate < date) return { ok: false, error: "শেষ তারিখ শুরুর তারিখের আগে হতে পারে না।" };
  const unitId = positiveId(form.unit_id);
  return {
    ok: true,
    row: {
      cycle_id: cycleId,
      unit_id: unitId,
      unit_key: unitId ?? 0,
      event_type: form.event_type,
      date,
      end_date: endDate,
      time_text: text(form.time_text),
      display_bn: text(form.display_bn),
      key_date: date,
      verification: "admin_approved",
      document_id: positiveId(form.document_id),
      updated_at: now.toISOString(),
    },
  };
}

export function buildUnitRow(code: string, nameBn: string, cycleId: number, now: Date): Result<UnitRowInput> {
  const c = code.trim();
  if (!c) return { ok: false, error: "ইউনিট কোড দিন।" };
  return { ok: true, row: { cycle_id: cycleId, code: c, name_bn: text(nameBn), updated_at: now.toISOString() } };
}

export function approvePayload(now: Date) {
  return { verification: "admin_approved" as const, updated_at: now.toISOString() };
}

export function dbErrorMessage(error: { code?: string; message: string }, kind: "unit" | "event"): string {
  if (error.code === "23505") {
    return kind === "unit" ? "এই কোডের ইউনিট আগেই আছে।" : "এই ইউনিট, ধরন ও তারিখের ইভেন্ট আগেই আছে।";
  }
  return `সংরক্ষণ ব্যর্থ: ${error.message}`;
}

export function emptyEventForm(): EventForm {
  return { event_type: "exam", unit_id: "", date: "", end_date: "", time_text: "", display_bn: "", document_id: "" };
}

export function eventToForm(ev: TimelineEventRow): EventForm {
  return {
    event_type: ev.event_type,
    unit_id: ev.unit_id ? String(ev.unit_id) : "",
    date: ev.date ?? "",
    end_date: ev.end_date ?? "",
    time_text: ev.time_text ?? "",
    display_bn: ev.display_bn ?? "",
    document_id: ev.document_id ? String(ev.document_id) : "",
  };
}

const bnDigits = (n: number) => n.toLocaleString("bn-BD", { useGrouping: false });

/**
 * Refusal message for deleting a unit or changing its code while events use it (null = allowed).
 * Delete: the FK would null unit_id but leave unit_key stale. Rename: the bot finds units by code,
 * so a renamed code makes the next notice create a duplicate unit with its own public events.
 */
export function unitGuardMessage(action: "delete" | "rename", used: number): string | null {
  if (used <= 0) return null;
  const n = bnDigits(used);
  return action === "delete"
    ? `এই ইউনিটে ${n}টি ইভেন্ট আছে — আগে সেগুলো সরান বা অন্য ইউনিটে নিন।`
    : `এই ইউনিটে ${n}টি ইভেন্ট আছে, তাই কোড বদলানো যাবে না — বট কোড দেখে ইউনিট চেনে। শুধু বাংলা নাম বদলাতে পারেন।`;
}
