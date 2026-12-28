import type { Metadata } from "next";
import { Suspense } from "react";
import { connection } from "next/server";
import { Loading } from "@/components/bits";
import { ToolPage } from "@/components/tools/tool-page";
import { MarkCalculator } from "@/components/tools/mark-calculator";
import { getSeason } from "@/lib/data";
import { isUnchecked } from "@/lib/facts";
import { newestActiveCycles } from "@/lib/timeline";

const TITLE = "Negative marking";
const SUB = "কয়টা ঠিক আর কয়টা ভুল দিলে ভুলের নম্বর কেটে কত থাকে।";

export const metadata: Metadata = { title: TITLE, description: SUB };

async function Calculator() {
  await connection();
  const season = await getSeason();
  // The calculator works without the rules, so a failed read only hides the list.
  const cycles = season.ok ? newestActiveCycles(season.data.cycles) : null;
  const rules = season.ok
    ? season.data.institutions.flatMap((i) => {
        const cycle = cycles?.get(i.id);
        const text = cycle?.negative_marking_bn?.trim();
        return cycle && text ? [{ slug: i.slug, name: i.name_bn, text, unchecked: isUnchecked(cycle) }] : [];
      })
    : [];
  return <MarkCalculator rules={rules} />;
}

export default function Page() {
  return (
    <ToolPage page="/tools/marks" title={TITLE} sub={SUB}>
      <Suspense fallback={<Loading />}>
        <Calculator />
      </Suspense>
    </ToolPage>
  );
}
