import { cacheLife } from "next/cache";
import { getSupabase } from "./supabase";
import { DEFAULT_APP, parseApp, parseNotices, type App, type Notice } from "./app-config";
import { cleanQuery, PAGE_SIZE } from "./circulars";
import type {
  PublicChange,
  PublicCycle,
  PublicEvent,
  PublicInstitution,
  PublicUnit,
} from "./types";

export type Loaded<T> = { ok: true; data: T } | { ok: false };

export type PublicDocument = {
  id: number;
  url: string;
  title: string | null;
  published_at: string | null;
};

export type Circular = PublicDocument & { institution_id: number };

/** `buttons`: [label, url] pairs under the channel post; missing before migration 0009. */
export type PublicPost = { text: string; posted_at: string; buttons?: [string, string][] | null };

/** Turns a Supabase result into Loaded<T>; never throws. */
export async function settle<T>(
  p: PromiseLike<{ data: T | null; error: unknown }>,
): Promise<Loaded<T>> {
  try {
    const { data, error } = await p;
    if (error || data === null || data === undefined) {
      console.error("supabase read failed", error ?? "no data");
      return { ok: false };
    }
    return { ok: true, data };
  } catch (err) {
    console.error("supabase read threw", err);
    return { ok: false };
  }
}

// Explicit column lists. documents and changes MUST NOT use "*": anon has
// column-level grants only on these.
const INSTITUTION_COLS =
  "id,slug,name_bn,name_en,short,category,aliases,official_url,logo_url";
const CYCLE_COLS =
  "id,institution_id,session,active,apply_url,admit_url,result_url,application_fee_bn,eligibility_bn,eligibility_rules,exam_pattern_bn,negative_marking_bn,second_time_bn,exam_centers_bn,verified_at,facts_url";
const UNIT_COLS = "id,cycle_id,code,name_bn";
const EVENT_COLS =
  "id,cycle_id,unit_id,event_type,date,end_date,time_text,display_bn,verification,document:documents!document_id(url,title)";
const CHANGE_COLS = "id,entity,entity_id,field,old_value,new_value,created_at";
const DOC_COLS = "id,url,title,published_at";

// PostgREST builders are untyped here; the column lists above define the shape.
const as = <T>(q: PromiseLike<unknown>) =>
  q as PromiseLike<{ data: T | null; error: unknown }>;

function institutions() {
  return as<PublicInstitution[]>(
    getSupabase().from("institutions").select(INSTITUTION_COLS).order("id"),
  );
}
function cycles() {
  return as<PublicCycle[]>(
    getSupabase().from("admission_cycles").select(CYCLE_COLS).order("id"),
  );
}
function units() {
  return as<PublicUnit[]>(getSupabase().from("units").select(UNIT_COLS).order("id"));
}
function events() {
  return as<PublicEvent[]>(
    getSupabase().from("timeline_events").select(EVENT_COLS).order("id"),
  );
}
function changes() {
  return as<PublicChange[]>(
    getSupabase()
      .from("changes")
      .select(CHANGE_COLS)
      .eq("status", "applied")
      .order("created_at", { ascending: false })
      .order("id", { ascending: false })
      .limit(500),
  );
}

export async function getSeason(): Promise<
  Loaded<{
    institutions: PublicInstitution[];
    cycles: PublicCycle[];
    units: PublicUnit[];
    events: PublicEvent[];
    changes: PublicChange[];
  }>
> {
  "use cache";
  cacheLife({ stale: 60, revalidate: 300, expire: 3600 });

  try {
    const [i, c, u, e, ch] = await Promise.all([
      settle(institutions()),
      settle(cycles()),
      settle(units()),
      settle(events()),
      settle(changes()),
    ]);
    if (!i.ok || !c.ok || !u.ok || !e.ok || !ch.ok) return { ok: false };
    return {
      ok: true,
      data: {
        institutions: i.data,
        cycles: c.data,
        units: u.data,
        events: e.data,
        changes: ch.data,
      },
    };
  } catch (err) {
    console.error("getSeason failed", err);
    return { ok: false };
  }
}

export type InstitutionDetail = {
  inst: PublicInstitution;
  cycles: PublicCycle[];
  units: PublicUnit[];
  events: PublicEvent[];
  changes: PublicChange[];
  documents: PublicDocument[];
};

/** ok with data:null means the slug does not exist (caller shows notFound). */
export async function getInstitution(
  slug: string,
): Promise<Loaded<InstitutionDetail | null>> {
  "use cache";
  cacheLife({ stale: 60, revalidate: 300, expire: 3600 });

  try {
    const db = getSupabase();
    let inst: PublicInstitution | null;
    try {
      const res = await as<PublicInstitution>(
        db.from("institutions").select(INSTITUTION_COLS).eq("slug", slug).maybeSingle(),
      );
      if (res.error) {
        console.error("supabase read failed", res.error);
        return { ok: false };
      }
      inst = res.data;
    } catch (err) {
      console.error("supabase read threw", err);
      return { ok: false };
    }
    if (!inst) return { ok: true, data: null };

    const cyc = await settle(
      as<PublicCycle[]>(
        db
          .from("admission_cycles")
          .select(CYCLE_COLS)
          .eq("institution_id", inst.id)
          .order("id"),
      ),
    );
    if (!cyc.ok) return { ok: false };
    const cycleIds = cyc.data.map((x) => x.id);

    const docs = settle(
      as<PublicDocument[]>(
        db
          .from("documents")
          .select(DOC_COLS)
          .eq("institution_id", inst.id)
          .order("published_at", { ascending: false, nullsFirst: false })
          .order("id", { ascending: false })
          .limit(20),
      ),
    );
    const none = <T,>(): Promise<Loaded<T[]>> => Promise.resolve({ ok: true, data: [] });
    const [u, e, ch, d] = await Promise.all([
      cycleIds.length
        ? settle(
            as<PublicUnit[]>(
              db.from("units").select(UNIT_COLS).in("cycle_id", cycleIds).order("id"),
            ),
          )
        : none<PublicUnit>(),
      cycleIds.length
        ? settle(
            as<PublicEvent[]>(
              db
                .from("timeline_events")
                .select(EVENT_COLS)
                .in("cycle_id", cycleIds)
                .order("id"),
            ),
          )
        : none<PublicEvent>(),
      cycleIds.length
        ? settle(
            as<PublicChange[]>(
              db
                .from("changes")
                .select(CHANGE_COLS)
                .eq("status", "applied")
                .in("cycle_id", cycleIds)
                .order("created_at", { ascending: false })
                .order("id", { ascending: false })
                .limit(500),
            ),
          )
        : none<PublicChange>(),
      docs,
    ]);
    if (!u.ok || !e.ok || !ch.ok || !d.ok) return { ok: false };
    return {
      ok: true,
      data: {
        inst,
        cycles: cyc.data,
        units: u.data,
        events: e.data,
        changes: ch.data,
        documents: d.data,
      },
    };
  } catch (err) {
    console.error("getInstitution failed", err);
    return { ok: false };
  }
}

export async function getUpdates(): Promise<
  Loaded<{
    documents: Circular[];
    changes: PublicChange[];
    posts: PublicPost[];
  }>
> {
  "use cache";
  cacheLife({ stale: 60, revalidate: 300, expire: 3600 });

  try {
    const db = getSupabase();
    const [d, ch, p] = await Promise.all([
      settle(
        as<Circular[]>(
          db
            .from("documents")
            .select(`${DOC_COLS},institution_id`)
            .order("published_at", { ascending: false, nullsFirst: false })
            .order("id", { ascending: false })
            .limit(50),
        ),
      ),
      settle(changes()),
      settle(as<PublicPost[]>(db.rpc("public_recent_posts"))),
    ]);
    if (!d.ok || !ch.ok) return { ok: false };
    // The RPC arrives in Task 5; until then (or on any RPC error) show no posts.
    return {
      ok: true,
      data: { documents: d.data, changes: ch.data, posts: p.ok ? p.data : [] },
    };
  } catch (err) {
    console.error("getUpdates failed", err);
    return { ok: false };
  }
}

/** One page of public notices, newest first, for one university or all. */
export async function getCirculars(
  page: number,
  inst: number | null,
  q: string,
): Promise<Loaded<{ items: Circular[]; total: number }>> {
  "use cache";
  cacheLife({ stale: 60, revalidate: 300, expire: 3600 });

  try {
    const filtered = (head: boolean) => {
      let query = getSupabase()
        .from("documents")
        .select(head ? "id" : `${DOC_COLS},institution_id`, head ? { count: "exact", head: true } : undefined);
      if (inst !== null) query = query.eq("institution_id", inst);
      const needle = cleanQuery(q);
      return needle ? query.ilike("title", `%${needle}%`) : query;
    };
    // Counted apart: asking for a page past the end is an error, not an empty page.
    const { count, error } = await filtered(true);
    if (error || count === null) {
      console.error("supabase read failed", error ?? "no count");
      return { ok: false };
    }
    const from = (page - 1) * PAGE_SIZE;
    if (from >= count) return { ok: true, data: { items: [], total: count } };
    const items = await settle(
      as<Circular[]>(
        filtered(false)
          .order("published_at", { ascending: false, nullsFirst: false })
          .order("id", { ascending: false })
          .range(from, from + PAGE_SIZE - 1),
      ),
    );
    return items.ok ? { ok: true, data: { items: items.data, total: count } } : { ok: false };
  } catch (err) {
    console.error("getCirculars failed", err);
    return { ok: false };
  }
}

const NOTICE_COLS = "id,kind,place,title,body,link_url,link_label,image_url,repeat,starts_at,ends_at";

export type AppState = { app: App; notices: Notice[] };

/** The admin's settings, notices and ads, straight from the database. `ok` is false when a part could not be read. */
export async function readApp(): Promise<AppState & { ok: boolean }> {
  try {
    const db = getSupabase();
    const [config, rows] = await Promise.all([
      db.rpc("public_app_config"),
      // RLS returns only what is switched on and inside its dates.
      db.from("announcements").select(NOTICE_COLS).order("id", { ascending: false }).limit(20),
    ]);
    if (config.error) console.error("app config read failed", config.error);
    if (rows.error) console.error("notices read failed", rows.error);
    return { ok: !config.error && !rows.error, app: parseApp(config.data), notices: parseNotices(rows.data) };
  } catch (err) {
    console.error("readApp failed", err);
    return { ok: false, app: DEFAULT_APP, notices: [] };
  }
}

/** The same for the page's own HTML. When it cannot be read, the site runs as normal without it. */
export async function getApp(): Promise<AppState> {
  "use cache";
  const { ok, app, notices } = await readApp();
  // Read again soon after a failure, so a page made in an outage (without maintenance mode) does not stay.
  cacheLife({ stale: 60, revalidate: ok ? 300 : 30, expire: 3600 });
  return { app, notices };
}
