import type { Metadata } from "next";
import { Suspense } from "react";
import { connection } from "next/server";
import { Loading } from "@/components/bits";
import { LoadError } from "@/components/empty-state";
import { ToolPage } from "@/components/tools/tool-page";
import { MeritHelper } from "@/components/tools/merit-helper";
import { OfficialMerit } from "@/components/tools/official-merit";
import { buildUnis } from "@/lib/catalog";
import { getSeason } from "@/lib/data";
import { dhakaToday } from "@/lib/dates";
import { safeExternalUrl } from "@/lib/timeline";

const TITLE = "Merit score";
const SUB = "জিপিএ আর পরীক্ষার নম্বর মিলিয়ে মোট কত হয়, দেখে নাও।";

export const metadata: Metadata = { title: TITLE, description: SUB };

async function Official() {
  await connection();
  const season = await getSeason();
  if (!season.ok) return <LoadError />;
  const sites = new Map(season.data.institutions.map((i) => [i.slug, safeExternalUrl(i.official_url)]));
  const items = buildUnis(season.data, dhakaToday(new Date())).flatMap((u) =>
    u.rules?.merit
      ? [{ slug: u.slug, name: u.name, merit: u.rules.merit, secondTime: u.secondTimeText, unchecked: u.unchecked, site: sites.get(u.slug) ?? null }]
      : [],
  );
  return items.length ? <OfficialMerit items={items} /> : null;
}

export default function Page() {
  return (
    <ToolPage page="/tools/merit" title={TITLE} sub={SUB}>
      <Suspense fallback={<Loading />}>
        <Official />
      </Suspense>
      <MeritHelper />
    </ToolPage>
  );
}
