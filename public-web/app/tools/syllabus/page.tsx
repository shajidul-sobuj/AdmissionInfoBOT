import type { Metadata } from "next";
import { Suspense } from "react";
import { connection } from "next/server";
import { Loading } from "@/components/bits";
import { ToolPage } from "@/components/tools/tool-page";
import { StudyPlanner } from "@/components/tools/study-planner";
import { buildUnis } from "@/lib/catalog";
import { getSeason } from "@/lib/data";
import { dhakaToday } from "@/lib/dates";
import { siteUrl } from "@/lib/site";

const TITLE = "Study planner";
const SUB = "কোন অধ্যায় শেষ আর কোনটা বাকি জানাও, পরীক্ষার আগে শেষ করার প্ল্যান তৈরি হবে। সব শুধু এই ব্রাউজারে থাকে।";

export const metadata: Metadata = { title: TITLE, description: SUB };

async function Planner() {
  await connection();
  const season = await getSeason();
  const today = dhakaToday(new Date());
  return <StudyPlanner unis={season.ok ? buildUnis(season.data, today) : []} today={today} site={new URL(siteUrl()).host} />;
}

export default function Page() {
  return (
    <ToolPage page="/tools/syllabus" title={TITLE} sub={SUB}>
      <Suspense fallback={<Loading />}>
        <Planner />
      </Suspense>
    </ToolPage>
  );
}
