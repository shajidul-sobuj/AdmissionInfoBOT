import type { Metadata } from "next";
import { Suspense } from "react";
import { connection } from "next/server";
import { Loading } from "@/components/bits";
import { ToolPage } from "@/components/tools/tool-page";
import { SyllabusChecklist } from "@/components/tools/syllabus-checklist";
import { buildUnis } from "@/lib/catalog";
import { getSeason } from "@/lib/data";
import { dhakaToday } from "@/lib/dates";

const TITLE = "Syllabus planner";
const SUB = "যা পড়তে হবে লিখে রাখো, শেষ হলে টিক দাও। শুধু এই ব্রাউজারে থাকে।";

export const metadata: Metadata = { title: TITLE, description: SUB };

async function Planner() {
  await connection();
  const season = await getSeason();
  const today = dhakaToday(new Date());
  return <SyllabusChecklist unis={season.ok ? buildUnis(season.data, today) : []} today={today} />;
}

export default function Page() {
  return (
    <ToolPage title={TITLE} sub={SUB}>
      <Suspense fallback={<Loading />}>
        <Planner />
      </Suspense>
    </ToolPage>
  );
}
