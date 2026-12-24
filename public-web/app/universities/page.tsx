import type { Metadata } from "next";
import { Suspense } from "react";
import { connection } from "next/server";
import { LoadError } from "@/components/empty-state";
import { UniversitySearch, type UniversityItem } from "@/components/university-search";
import { getSeason } from "@/lib/data";
import { dhakaToday } from "@/lib/dates";
import { selectApplying } from "@/lib/home";
import { localLogo } from "@/lib/logos";
import { stageOf } from "@/lib/stage";
import { buildTimeline } from "@/lib/timeline";

export const metadata: Metadata = {
  title: "ভার্সিটি · ভর্তি তথ্য লাগবে",
  description: "বিশ্ববিদ্যালয়ের নাম বা সংক্ষেপ দিয়ে খুঁজুন; আবেদন চলছে কি না এক নজরে দেখুন।",
};

async function Content() {
  // "Today" must be read per request, never inside a cached function.
  await connection();
  const season = await getSeason();
  if (!season.ok) return <LoadError />;

  const today = dhakaToday(new Date());
  const { past, upcoming } = buildTimeline(season.data, today);
  const rows = [...past, ...upcoming].flatMap((g) => g.rows);
  const applyingInst = new Set(selectApplying(rows, today).map((r) => r.inst.id));

  const items: UniversityItem[] = season.data.institutions.map((inst) => ({
    slug: inst.slug,
    name_bn: inst.name_bn,
    name_en: inst.name_en,
    short: inst.short,
    category: inst.category,
    aliases: inst.aliases,
    logo: localLogo(inst.logo_url),
    stage: stageOf(
      rows.filter((r) => r.inst.id === inst.id),
      today,
    ),
    applying: applyingInst.has(inst.id),
  }));
  return <UniversitySearch items={items} />;
}

export default function UniversitiesPage() {
  return (
    <main>
      <h1 className="mb-4 text-3xl font-bold">ভার্সিটি</h1>
      <Suspense fallback={<p className="text-muted">লোড হচ্ছে…</p>}>
        <Content />
      </Suspense>
    </main>
  );
}
