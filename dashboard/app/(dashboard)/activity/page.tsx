import Link from "next/link";
import { Suspense } from "react";
import { Badge } from "@/components/status-badge";
import { PageSkeleton } from "@/components/page-skeleton";
import { activityHref, dayHeading, parseActivityFilters, type ActivityLevel } from "@/lib/activity";
import { AGENTS } from "@/lib/agents";
import type { ActivityRow } from "@/lib/db-types";
import { firstParam } from "@/lib/format";
import { requireAdmin } from "@/lib/supabase/require-admin";

const ACTIVITY_PAGE_SIZE = 50;
const LEVEL_LABEL: Record<ActivityLevel, string> = { info: "তথ্য", warn: "সতর্কতা", error: "ত্রুটি" };
const LEVEL_TONE = { info: "info", warn: "warning", error: "danger" } as const;
const AGENT_NAME: Record<string, string> = {
  ...Object.fromEntries(AGENTS.map((a) => [a.key, a.nameBn])),
  admin: "অ্যাডমিন (আপনি)",
};

const timeFmt = new Intl.DateTimeFormat("bn-BD", { timeZone: "Asia/Dhaka", hour: "2-digit", minute: "2-digit" });

type Props = { searchParams: Promise<{ agent?: string | string[]; level?: string | string[]; before?: string | string[] }> };

function href(agent?: string, level?: string, before?: string) {
  const sp = new URLSearchParams();
  if (agent) sp.set("agent", agent);
  if (level) sp.set("level", level);
  if (before) sp.set("before", before);
  const qs = sp.toString();
  return qs ? `/activity?${qs}` : "/activity";
}

function Chip({ active, to, children }: { active: boolean; to: string; children: React.ReactNode }) {
  return (
    <Link
      href={to}
      aria-current={active ? "true" : undefined}
      className={`inline-flex min-h-9 items-center rounded-lg px-3 text-xs font-medium transition ${
        active
          ? "bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-950"
          : "bg-zinc-100 text-zinc-700 hover:bg-zinc-200 dark:bg-zinc-800 dark:text-zinc-300 dark:hover:bg-zinc-700"
      }`}
    >
      {children}
    </Link>
  );
}

async function ActivityContent({ searchParams }: Props) {
  const { supabase } = await requireAdmin();
  const raw = await searchParams;
  const { agent, level, before } = parseActivityFilters({
    agent: firstParam(raw.agent),
    level: firstParam(raw.level),
    before: firstParam(raw.before),
  });

  let query = supabase
    .from("activity_feed")
    .select("at,agent,level,title,ref_type,ref_id")
    .not("at", "is", null)
    .order("at", { ascending: false })
    .limit(ACTIVITY_PAGE_SIZE);
  if (agent) query = query.eq("agent", agent);
  if (level) query = query.eq("level", level);
  if (before) query = query.lt("at", before);
  const { data, error } = await query;
  const rows = (data ?? []) as ActivityRow[];
  const now = new Date();
  const nextBefore = rows.length === ACTIVITY_PAGE_SIZE ? rows[rows.length - 1].at : undefined;

  const headings = rows.map((r, i) => {
    const day = dayHeading(r.at, now);
    return i === 0 || day !== dayHeading(rows[i - 1].at, now) ? day : null;
  });
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-zinc-950 dark:text-zinc-50">
          কার্যকলাপ <span className="text-base font-normal text-zinc-500">(Activity)</span>
        </h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          সব এজেন্ট আর আপনার সিদ্ধান্ত এক জায়গায়, নতুনগুলো আগে।
        </p>
      </div>

      <div className="space-y-2 rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 text-xs font-medium text-zinc-500">এজেন্ট:</span>
          <Chip active={!agent} to={href(undefined, level)}>সব</Chip>
          {[...AGENTS.map((a) => a.key), "admin"].map((k) => (
            <Chip key={k} active={agent === k} to={href(k, level)}>
              {AGENT_NAME[k]}
            </Chip>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 text-xs font-medium text-zinc-500">ধরন:</span>
          <Chip active={!level} to={href(agent)}>সব</Chip>
          {(Object.keys(LEVEL_LABEL) as ActivityLevel[]).map((l) => (
            <Chip key={l} active={level === l} to={href(agent, l)}>
              {LEVEL_LABEL[l]}
            </Chip>
          ))}
        </div>
      </div>

      {error && (
        <p role="alert" className="rounded-xl bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950/50 dark:text-red-300">
          ডেটা আনতে সমস্যা: {error.message}
        </p>
      )}

      {rows.length === 0 ? (
        <p className="text-sm text-zinc-600 dark:text-zinc-400">এই ফিল্টারে কোনো কার্যকলাপ নেই।</p>
      ) : (
        <ol className="space-y-1">
          {rows.map((r, i) => {
            const heading = headings[i];
            const to = activityHref(r.ref_type, r.ref_id, r.agent);
            const title = r.title || "—";
            return (
              <li key={`${r.at}-${r.ref_type}-${r.ref_id}-${i}`}>
                {heading && (
                  <h2 className="pt-4 pb-1 text-sm font-semibold text-zinc-500 dark:text-zinc-400">{heading}</h2>
                )}
                <div className="flex flex-wrap items-start gap-x-3 gap-y-1 rounded-xl border border-zinc-200 bg-white px-3 py-2 text-sm dark:border-zinc-800 dark:bg-zinc-900">
                  <time dateTime={r.at} className="w-14 shrink-0 font-mono text-xs text-zinc-500">
                    {timeFmt.format(new Date(r.at))}
                  </time>
                  <span className="shrink-0 font-medium text-zinc-800 dark:text-zinc-200">
                    {AGENT_NAME[r.agent] ?? r.agent}
                  </span>
                  <Badge tone={LEVEL_TONE[r.level] ?? "neutral"}>{LEVEL_LABEL[r.level] ?? r.level}</Badge>
                  {to ? (
                    <Link href={to} className="min-w-0 flex-1 break-words text-zinc-700 hover:underline dark:text-zinc-300">
                      {title}
                    </Link>
                  ) : (
                    <span className="min-w-0 flex-1 break-words text-zinc-700 dark:text-zinc-300">{title}</span>
                  )}
                </div>
              </li>
            );
          })}
        </ol>
      )}

      <div className="flex justify-between gap-2">
        {before ? (
          <Link href={href(agent, level)} className="rounded-lg px-3 py-2 text-sm text-zinc-700 hover:bg-zinc-100 dark:text-zinc-300 dark:hover:bg-zinc-800">
            ← সর্বশেষে ফিরুন
          </Link>
        ) : (
          <span />
        )}
        {nextBefore && (
          <Link href={href(agent, level, nextBefore)} className="rounded-lg px-3 py-2 text-sm text-zinc-700 hover:bg-zinc-100 dark:text-zinc-300 dark:hover:bg-zinc-800">
            আরও পুরনো →
          </Link>
        )}
      </div>
    </div>
  );
}

export default function ActivityPage(props: Props) {
  return (
    <Suspense fallback={<PageSkeleton />}>
      <ActivityContent {...props} />
    </Suspense>
  );
}
