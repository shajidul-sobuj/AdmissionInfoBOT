import type { Metadata } from "next";
import { Suspense } from "react";
import { connection } from "next/server";
import { Loading, PageHead } from "@/components/bits";
import { LoadError } from "@/components/empty-state";
import { StaleNote } from "@/components/stale-note";
import { UniversitySearch } from "@/components/university-search";
import { buildUnis } from "@/lib/catalog";
import { getSeason } from "@/lib/data";
import { dhakaToday } from "@/lib/dates";

export const metadata: Metadata = {
  title: "Universities",
  description: "বিশ্ববিদ্যালয়ের নাম বা সংক্ষেপ দিয়ে খোঁজো। আবেদন চলছে কি না, তুমি যোগ্য কি না, এক নজরে।",
};

async function Content() {
  // "Today" must be read per request, never inside a cached function.
  await connection();
  const season = await getSeason();
  if (!season.ok) return <LoadError />;
  const today = dhakaToday(new Date());
  return (
    <>
      <StaleNote today={today} />
      <UniversitySearch unis={buildUnis(season.data, today)} today={today} />
    </>
  );
}

export default function UniversitiesPage() {
  return (
    <>
      <PageHead title="Universities" sub="কার্ডে চাপলে তারিখ, যোগ্যতা, ফি আর অফিসিয়াল লিংক।" />
      <Suspense fallback={<Loading />}>
        <Content />
      </Suspense>
    </>
  );
}
