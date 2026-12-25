import type { Metadata } from "next";
import { Suspense } from "react";
import { connection } from "next/server";
import { Loading, PageHead } from "@/components/bits";
import { LoadError } from "@/components/empty-state";
import { MonthView } from "@/components/month-view";
import { SavedScope } from "@/components/saved-scope";
import { StaleNote } from "@/components/stale-note";
import { TimelineFilters, timelineHref, type TimelineQuery } from "@/components/timeline-filters";
import { TimelineList } from "@/components/timeline-list";
import { getSeason } from "@/lib/data";
import { dhakaToday } from "@/lib/dates";
import { CATEGORY_LABELS, EVENT_GROUPS, filterGroups } from "@/lib/labels";
import { parseMonth } from "@/lib/month";
import { buildTimeline } from "@/lib/timeline";

export const metadata: Metadata = {
  title: "ক্যালেন্ডার",
  description: "সব বিশ্ববিদ্যালয়ের আবেদন, প্রবেশপত্র, ভর্তি পরীক্ষা ও ফলাফলের যাচাই করা তারিখ।",
};

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

const one = (v: string | string[] | undefined) => (typeof v === "string" ? v : undefined);

async function Content({ searchParams }: { searchParams: SearchParams }) {
  // "Today" must be read per request, never inside a cached function.
  await connection();
  const sp = await searchParams;
  const season = await getSeason();
  if (!season.ok) return <LoadError />;

  const today = dhakaToday(new Date());
  const all = buildTimeline(season.data, today);
  const cats = [
    ...new Set(
      [...all.past, ...all.upcoming].flatMap((g) =>
        g.rows.map((r) => r.inst.category).filter((c): c is string => !!c && c in CATEGORY_LABELS),
      ),
    ),
  ].sort();
  const month = one(sp.view) === "month";
  const q: TimelineQuery = {
    view: month ? "month" : undefined,
    m: month ? parseMonth(one(sp.m), today) : undefined,
    type: EVENT_GROUPS.find((g) => g.key === one(sp.type))?.key,
    cat: cats.find((c) => c === one(sp.cat)),
    saved: one(sp.saved) === "1" ? "1" : undefined,
  };
  const past = filterGroups(all.past, q.type, q.cat);
  const upcoming = filterGroups(all.upcoming, q.type, q.cat);
  const rows = [...past, ...upcoming].flatMap((g) => g.rows);

  return (
    <>
      <StaleNote today={today} />
      <TimelineFilters q={q} categories={cats} />
      <SavedScope active={!!q.saved} slugs={[...new Set(rows.map((r) => r.inst.slug))]}>
        {month ? (
          <MonthView
            rows={rows}
            month={q.m!}
            day={one(sp.d)}
            today={today}
            href={(m, d) => timelineHref({ ...q, m, d })}
            countable={!q.saved}
          />
        ) : (
          <TimelineList
            past={past}
            upcoming={upcoming}
            today={today}
            emptyUpcoming={
              <p className="empty mt-4">
                {q.type || q.cat ? "এই ফিল্টারে সামনে কোনো তারিখ নেই। ফিল্টার বদলে দেখো।" : "সামনে কোনো তারিখ নেই। ঘোষণা হলে এখানে দেখাবে।"}
              </p>
            }
          />
        )}
      </SavedScope>
    </>
  );
}

export default function TimelinePage(props: { searchParams: SearchParams }) {
  return (
    <>
      <PageHead title="ক্যালেন্ডার" sub="পুরো সিজনের আবেদন, পরীক্ষা আর ফলের তারিখ। প্রতিটির পাশে সূত্র আছে।" />
      <Suspense fallback={<Loading />}>
        <Content searchParams={props.searchParams} />
      </Suspense>
    </>
  );
}
