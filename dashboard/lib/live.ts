import type { SupabaseClient } from "@supabase/supabase-js";

const CHECK_MS = 10_000;
const REFRESH_MS = 60_000;
const IDLE_MS = 2_000;
/** A refresh follows a check this recent: when the server cannot be reached, a refresh reloads the whole page. */
const FRESH_MS = 4_000;

/** An open editor. The search form (method=get) is not one. */
const EDITOR = "main textarea, main form:not([method=get])";

/** Next.js keeps visited pages in the document with display:none; their forms are not open. */
export function editorOpen(root: ParentNode): boolean {
  return [...root.querySelectorAll(EDITOR)].some((el) => el.getClientRects().length > 0);
}

/** What the live updater should do now. */
export function liveAction(s: {
  now: number;
  hidden: boolean;
  /** A form is open; its text must survive. */
  editing: boolean;
  /** A list with one-click decisions: the admin loads new rows, so the wrong post is never approved. */
  manual: boolean;
  online: boolean;
  lastInput: number;
  lastCheck: number;
  lastRefresh: number;
  dirty: boolean;
}): "wait" | "check" | "refresh" {
  if (s.hidden) return "wait";
  const sinceCheck = s.now - s.lastCheck;
  const due = s.dirty || s.now - s.lastRefresh >= REFRESH_MS;
  if (due && s.online && !s.editing && !s.manual && s.now - s.lastInput >= IDLE_MS) {
    return sinceCheck <= FRESH_MS ? "refresh" : "check";
  }
  return sinceCheck >= CHECK_MS ? "check" : "wait";
}

/**
 * A short text that changes when the bot or another admin changes something. A few tiny reads, so the
 * full page is only loaded again when there is something new. Throws when the database cannot be read.
 */
export async function readPulse(supabase: SupabaseClient): Promise<string> {
  const signal = AbortSignal.timeout(8_000); // a dead connection must show as one
  const latest = (table: string, column: string) =>
    supabase.from(table).select(column).order(column, { ascending: false, nullsFirst: false }).limit(1).abortSignal(signal);
  const results = await Promise.all([
    supabase.from("worker_runs").select("id,status").order("id", { ascending: false }).limit(1).abortSignal(signal),
    supabase
      .from("changes")
      .select("id", { count: "exact" })
      .eq("status", "pending")
      .order("id", { ascending: false })
      .limit(1)
      .abortSignal(signal),
    latest("posts", "updated_at"),
    latest("documents", "id"), // its other columns are closed to this login; a finished run covers them
    latest("settings", "updated_at"),
  ]);
  const failed = results.find((r) => r.error);
  if (failed?.error) throw new Error(failed.error.message);
  return JSON.stringify(results.map((r) => [r.data, r.count]));
}
