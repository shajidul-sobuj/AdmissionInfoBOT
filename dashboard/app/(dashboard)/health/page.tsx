import Link from "next/link";
import { Suspense, type ReactNode } from "react";
import { PageSkeleton } from "@/components/page-skeleton";
import { StatusPill } from "@/components/status-pill";
import { IssuePanel, NowCard } from "@/components/system-status";
import {
  AGENTS,
  SERVICE_GROUPS,
  SERVICE_LABELS,
  cronStatus,
  healthFreshness,
  usagePercent,
  type HealthStatus,
} from "@/lib/agents";
import { formatTimeAgoBn } from "@/lib/format";
import { requireAdmin } from "@/lib/supabase/require-admin";
import { loadSystem } from "@/lib/system-data";
import { findIssues, lastStartedAt, offItems, type PublicSiteStatus } from "@/lib/system-status";

type Row = { service: string; status: HealthStatus; detail: string; latency: number | null; checkedAt: string | null };

const PUBLIC_SITE: Record<PublicSiteStatus, { status: HealthStatus; detail: string }> = {
  ok: { status: "ok", detail: "খুলছে, তথ্যও আসছে" },
  no_data: { status: "down", detail: "খুলছে, কিন্তু তথ্য আসছে না" },
  unreachable: { status: "down", detail: "খুলছে না" },
  not_set: { status: "unknown", detail: "দেখতে চাইলে PUBLIC_SITE_URL সেট করুন" },
};

const headClass = "text-sm font-semibold text-zinc-600 dark:text-zinc-400";
const listClass =
  "divide-y divide-zinc-200 overflow-hidden rounded-2xl border border-zinc-200 bg-white dark:divide-zinc-800 dark:border-zinc-800 dark:bg-zinc-900";
const rowClass =
  "flex min-h-11 items-center justify-between gap-3 px-4 py-2.5 text-sm text-zinc-800 hover:bg-zinc-50 dark:text-zinc-200 dark:hover:bg-zinc-800/60";

/** Labelled rows, each leading to the page where it can be changed. */
function LinkList({ id, title, rows }: { id: string; title: string; rows: { label: string; href: string; value: ReactNode }[] }) {
  return (
    <section aria-labelledby={id} className="space-y-2">
      <h2 id={id} className={headClass}>{title}</h2>
      <ul className={listClass}>
        {rows.map((r) => (
          <li key={r.label}>
            <Link href={r.href} className={rowClass}>
              <span className="min-w-0 break-words">{r.label}</span>
              <span className="shrink-0 font-semibold">{r.value}</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

async function HealthContent() {
  const { supabase } = await requireAdmin();
  const now = new Date();
  const { system, queue } = await loadSystem(supabase, now);
  const byService = new Map(system.health.map((r) => [r.service, r]));
  const lastStarted = lastStartedAt(system.byAgent);
  const agentsOn = AGENTS.filter((a) => system.enabled(a.key)).length;
  const sourcesOn = system.sources.filter((s) => s.enabled).length;
  const switches = [
    { label: "এজেন্ট চালু", value: `${agentsOn}/${AGENTS.length}`, href: "/agents" },
    { label: "সোর্স চালু", value: `${sourcesOn}/${system.sources.length}`, href: "/sources" },
    ...offItems(system).map((o) => ({ ...o, value: <StatusPill status="off" /> })),
  ];
  const waiting = [
    { label: "অনুমোদনের অপেক্ষায় পোস্ট", value: queue.pendingPosts, href: "/posts" },
    { label: "রিভিউয়ের অপেক্ষায় পরিবর্তন", value: queue.pendingChanges, href: "/changes" },
    { label: "পাঠানোর অপেক্ষায় পোস্ট", value: queue.scheduledPosts, href: "/posts?status=scheduled" },
    { label: "রিভিউ দরকার এমন নোটিশ", value: queue.reviewDocuments, href: "/documents?status=needs_review" },
    { label: "AI পড়ার অপেক্ষায় নোটিশ (পুরনোগুলো অল্প অল্প করে)", value: queue.unreadDocuments, href: "/documents?status=fetched" },
    { label: "অ্যাপে এখন দেখাচ্ছে এমন নোটিশ ও বিজ্ঞাপন", value: queue.liveNotices, href: "/notices" },
  ];

  const rowFor = (service: string): Row => {
    if (service === "public-site") return { service, ...PUBLIC_SITE[system.publicSite], latency: null, checkedAt: null };
    if (service === "cron") {
      return {
        service,
        status: cronStatus(lastStarted, now),
        detail: lastStarted ? "শেষ রান থেকে হিসাব" : "এখনো কোনো রান হয়নি",
        latency: null,
        checkedAt: lastStarted,
      };
    }
    const r = byService.get(service);
    if (!r) return { service, status: "unknown", detail: "এখনো চেক হয়নি", latency: null, checkedAt: null };
    const status = healthFreshness(r.status, r.checked_at, now);
    return {
      service,
      status,
      detail: status === "unknown" && r.status !== "unknown" ? "পুরনো তথ্য" : (r.detail ?? ""),
      latency: r.latency_ms,
      checkedAt: r.checked_at,
    };
  };

  const groups = SERVICE_GROUPS.map((g) => ({ ...g, rows: g.services.map(rowFor) }));

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-zinc-950 dark:text-zinc-50">
          লাইভ স্ট্যাটাস <span className="text-base font-normal text-zinc-500">(Live status)</span>
        </h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          কী চলছে, কী বন্ধ, কোথায় সমস্যা। কিছু বদলালে পেজ নিজে থেকেই আপডেট হয়।
        </p>
      </div>

      <NowCard system={system} now={now} />
      <IssuePanel issues={findIssues(system, now)} />

      <div className="grid items-start gap-5 lg:grid-cols-2">
        <LinkList id="switches" title="চালু ও বন্ধ" rows={switches} />
        <LinkList id="waiting" title="জমে থাকা কাজ" rows={waiting} />
      </div>

      {groups.map((g) => (
        <section key={g.titleBn} aria-labelledby={`g-${g.titleBn}`} className="space-y-2">
          <h2 id={`g-${g.titleBn}`} className={headClass}>
            {g.titleBn}
          </h2>
          <ul className={listClass}>
            {g.rows.map((r) => (
              <li key={r.service} className="flex flex-col gap-2 p-4 sm:flex-row sm:items-center sm:justify-between">
                <div className="min-w-0 sm:flex-1">
                  <p className="font-medium text-zinc-950 dark:text-zinc-50">{SERVICE_LABELS[r.service] ?? r.service}</p>
                  {r.detail && <p className="text-sm break-words text-zinc-600 dark:text-zinc-400">{r.detail}</p>}
                  <UsageBar detail={r.detail} status={r.status} />
                </div>
                <div className="flex shrink-0 flex-wrap items-center gap-3 text-xs text-zinc-500 dark:text-zinc-400">
                  {r.latency !== null && <span className="font-mono">{r.latency}ms</span>}
                  {r.checkedAt && <span>চেক: {formatTimeAgoBn(r.checkedAt, now)}</span>}
                  <StatusPill status={r.status} />
                </div>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

const BAR_COLOR: Record<HealthStatus, string> = {
  ok: "bg-emerald-500",
  degraded: "bg-amber-500",
  down: "bg-red-500",
  unknown: "bg-zinc-400",
};

/** Free-plan usage as a bar; the text above already states the numbers. */
function UsageBar({ detail, status }: { detail: string; status: HealthStatus }) {
  const pct = usagePercent(detail);
  if (pct === null) return null;
  return (
    <div
      role="progressbar"
      aria-label="ফ্রি সীমার কতটা ব্যবহার হয়েছে"
      aria-valuenow={pct}
      aria-valuemin={0}
      aria-valuemax={100}
      className="mt-2 h-2 w-full max-w-xs overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800"
    >
      <div className={`h-full rounded-full ${BAR_COLOR[status]}`} style={{ width: `${Math.max(pct, 2)}%` }} />
    </div>
  );
}

export default function HealthPage() {
  return (
    <Suspense fallback={<PageSkeleton />}>
      <HealthContent />
    </Suspense>
  );
}
