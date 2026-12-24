import type { Metadata } from "next";
import { Suspense } from "react";
import { connection } from "next/server";
import { EmptyState, LoadError } from "@/components/empty-state";
import { SavedScope } from "@/components/saved-scope";
import { TimelineFilters } from "@/components/timeline-filters";
import { TimelineList } from "@/components/timeline-list";
import { getSeason } from "@/lib/data";
import { dhakaToday } from "@/lib/dates";
import { CATEGORY_LABELS, filterGroups } from "@/lib/labels";
import { buildTimeline } from "@/lib/timeline";

export const metadata: Metadata = { title: "টাইমলাইন · ভর্তি তথ্য লাগবে" };

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

const one = (v: string | string[] | undefined) => (typeof v === "string" ? v : undefined);

async function TimelineContent({
  searchParams,
}: {
  searchParams: SearchParams;
}) {
  // "Today" must be read per request, never inside a cached function.
  await connection();
  const sp = await searchParams;
  const season = await getSeason();
  if (!season.ok) return <LoadError />;

  const today = dhakaToday(new Date());
  const all = buildTimeline(season.data, today);
  const type = one(sp.type);
  const cat = one(sp.cat);
  const cats = [
    ...new Set(
      [...all.past, ...all.upcoming].flatMap((g) =>
        g.rows.map((r) => r.inst.category).filter((c): c is string => !!c && c in CATEGORY_LABELS),
      ),
    ),
  ].sort();
  const past = filterGroups(all.past, type, cat);
  const upcoming = filterGroups(all.upcoming, type, cat);
  const saved = one(sp.saved) === "1";
  const filtered = !!(type || cat);
  const slugs = [
    ...new Set([...past, ...upcoming].flatMap((g) => g.rows.map((r) => r.inst.slug))),
  ];
  const noData = all.past.length + all.upcoming.length === 0;

  return (
    <>
      <TimelineFilters type={type} cat={cat} saved={saved} categories={cats} />
      <SavedScope active={saved} slugs={slugs}>
        <TimelineList
          past={past}
          upcoming={upcoming}
          today={today}
          emptyUpcoming={
            <EmptyState
              title={noData ? "এখনো কোনো তারিখ যাচাই হয়নি" : filtered ? "এই ফিল্টারে কিছু নেই" : "আসন্ন কোনো তারিখ নেই"}
              body={
                noData
                  ? "যাচাইকৃত তারিখ যোগ হলে এখানে দেখা যাবে। নতুন খবর সবার আগে চ্যানেলে।"
                  : filtered
                    ? "ফিল্টার বদলে দেখুন, অথবা সব তারিখ দেখতে ফিল্টার সরান।"
                    : "নতুন তারিখ যোগ হলে এখানে দেখা যাবে। নতুন খবর সবার আগে চ্যানেলে।"
              }
            />
          }
        />
      </SavedScope>
    </>
  );
}

export default function TimelinePage(props: { searchParams: SearchParams }) {
  return (
    <main>
      <h1 className="mb-4 text-3xl font-bold">টাইমলাইন</h1>
      <Suspense fallback={<p className="text-muted">লোড হচ্ছে…</p>}>
        <TimelineContent searchParams={props.searchParams} />
      </Suspense>
    </main>
  );
}
