import type { Metadata } from "next";
import { Suspense } from "react";
import { connection } from "next/server";
import { Loading, PageHead } from "@/components/bits";
import { LoadError } from "@/components/empty-state";
import { FocusTimer } from "@/components/tools/focus-timer";
import { MeritHelper } from "@/components/tools/merit-helper";
import { OfficialMerit } from "@/components/tools/official-merit";
import { PhotoResizer } from "@/components/tools/photo-resizer";
import { SyllabusChecklist } from "@/components/tools/syllabus-checklist";
import { buildUnis } from "@/lib/catalog";
import { getSeason } from "@/lib/data";
import { dhakaToday } from "@/lib/dates";
import { safeExternalUrl } from "@/lib/timeline";

export const metadata: Metadata = {
  title: "টুলস",
  description: "মেরিট স্কোর, ছবি ও স্বাক্ষর রিসাইজ, ফোকাস টাইমার ও সিলেবাস চেকলিস্ট। সব তোমার ব্রাউজারেই চলে।",
};

async function Official() {
  await connection();
  const season = await getSeason();
  if (!season.ok) return <LoadError />;
  const sites = new Map(season.data.institutions.map((i) => [i.slug, safeExternalUrl(i.official_url)]));
  const items = buildUnis(season.data, dhakaToday(new Date())).flatMap((u) =>
    u.rules?.merit
      ? [{ slug: u.slug, name: u.name, merit: u.rules.merit, secondTime: u.secondTimeText, site: sites.get(u.slug) ?? null }]
      : [],
  );
  return items.length ? <OfficialMerit items={items} /> : null;
}

export default function ToolsPage() {
  return (
    <>
      <PageHead title="টুলস" sub="সব হিসাব তোমার ব্রাউজারেই হয়, কোথাও কিছু পাঠানো হয় না।" />
      <div className="stack" id="merit">
        <Suspense fallback={<Loading />}>
          <Official />
        </Suspense>
        <MeritHelper />
        <PhotoResizer />
        <FocusTimer />
        <SyllabusChecklist />
      </div>
    </>
  );
}
