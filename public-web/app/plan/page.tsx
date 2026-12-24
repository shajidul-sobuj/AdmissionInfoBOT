import type { Metadata } from "next";
import { Suspense } from "react";
import { connection } from "next/server";
import { LoadError } from "@/components/empty-state";
import { PlanView, type PlanInstitution } from "@/components/plan-view";
import { getSeason } from "@/lib/data";
import { dhakaToday } from "@/lib/dates";
import { eventLabel } from "@/lib/labels";
import { buildTimeline, newestActiveCycles } from "@/lib/timeline";

export const metadata: Metadata = { title: "আমার প্ল্যান · ভর্তি তথ্য লাগবে" };

async function PlanContent() {
  // "Today" must be read per request, never inside a cached function.
  await connection();
  const season = await getSeason();
  if (!season.ok) return <LoadError />;

  const today = dhakaToday(new Date());
  const { upcoming } = buildTimeline(season.data, today);
  const rows = upcoming.flatMap((g) => g.rows);
  const cycles = newestActiveCycles(season.data.cycles);

  const institutions: PlanInstitution[] = season.data.institutions.map((inst) => ({
    slug: inst.slug,
    name: inst.short ?? inst.name_bn,
    fee: cycles.get(inst.id)?.application_fee_bn ?? null,
    events: rows
      .filter((r) => r.inst.id === inst.id)
      .map((r) => ({
        id: r.event.id,
        date: r.event.date!,
        endDate: r.event.end_date,
        type: r.event.event_type,
        label: eventLabel(r.event.event_type),
        unit: r.unit?.name_bn ?? null,
        url: r.source?.href ?? null,
      })),
  }));

  return <PlanView institutions={institutions} />;
}

export default function PlanPage() {
  return (
    <main>
      <h1 className="mb-2 text-3xl font-bold">আমার প্ল্যান</h1>
      <Suspense fallback={<p className="text-muted">লোড হচ্ছে…</p>}>
        <PlanContent />
      </Suspense>
    </main>
  );
}
