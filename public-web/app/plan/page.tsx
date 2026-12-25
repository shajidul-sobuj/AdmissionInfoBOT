import type { Metadata } from "next";
import { Suspense } from "react";
import { connection } from "next/server";
import { Loading, PageHead } from "@/components/bits";
import { LoadError } from "@/components/empty-state";
import { PlanView } from "@/components/plan/plan-view";
import { StaleNote } from "@/components/stale-note";
import { buildUnis, latestNotices } from "@/lib/catalog";
import { getSeason, getUpdates } from "@/lib/data";
import { dhakaToday } from "@/lib/dates";
import { siteUrl } from "@/lib/site";

export const metadata: Metadata = {
  title: "Profile",
  description: "তোমার সেভ করা ভার্সিটি, পরীক্ষার রুটিন, ফি আর নিজের ডেডলাইন। সব তোমার ফোনেই থাকে।",
};

async function Content() {
  // "Today" must be read per request, never inside a cached function.
  await connection();
  const [season, updates] = await Promise.all([getSeason(), getUpdates()]);
  if (!season.ok) return <LoadError />;
  const today = dhakaToday(new Date());
  return (
    <>
      <StaleNote today={today} />
      <PlanView
        unis={buildUnis(season.data, today)}
        notices={updates.ok ? latestNotices(updates.data.documents, season.data.institutions, today) : {}}
        today={today}
        site={new URL(siteUrl()).host} />
    </>
  );
}

export default function PlanPage() {
  return (
    <>
      <PageHead title="Profile" sub="লগইন লাগে না। এখানকার সব তথ্য শুধু এই ফোন বা ব্রাউজারে থাকে।" />
      <Suspense fallback={<Loading />}>
        <Content />
      </Suspense>
    </>
  );
}
