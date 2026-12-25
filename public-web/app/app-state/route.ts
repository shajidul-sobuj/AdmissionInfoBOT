import { connection } from "next/server";
import { readApp } from "@/lib/data";

/**
 * The admin's current settings and notices. Pages are served from a cache that can be old when nobody
 * opened them for a while, so the browser asks here as well. The host's cache keeps the answer for a
 * minute: the database sees about one read a minute, however many students visit.
 */
export async function GET() {
  await connection();
  const { ok, ...state } = await readApp();
  return ok
    ? Response.json(state, { headers: { "cache-control": "public, max-age=0, s-maxage=60" } })
    : new Response(null, { status: 503, headers: { "cache-control": "no-store" } });
}
