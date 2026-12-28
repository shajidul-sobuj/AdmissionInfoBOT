import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { connection } from "next/server";
import { Loading, PageHead, Unchecked } from "@/components/bits";
import { LoadError } from "@/components/empty-state";
import { PageGate } from "@/components/page-gate";
import { isBucket } from "@/lib/catalog";
import { compareRows } from "@/lib/compare";
import { getInstitution, getSeason } from "@/lib/data";
import { dhakaToday } from "@/lib/dates";
import { isUnchecked } from "@/lib/facts";
import { newestActiveCycles } from "@/lib/timeline";

export const metadata: Metadata = {
  title: "Compare",
  description: "দুই বিশ্ববিদ্যালয়ের ভর্তির তারিখ, ফি, যোগ্যতা আর পরীক্ষার নিয়ম পাশাপাশি দেখো।",
};

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

async function Content({ searchParams }: { searchParams: SearchParams }) {
  // "Today" must be read per request, never inside a cached function.
  await connection();
  const [sp, season] = await Promise.all([searchParams, getSeason()]);
  if (!season.ok) return <LoadError />;
  const list = season.data.institutions.filter((i) => !isBucket(i.slug));
  const known = (v: string | string[] | undefined) => list.find((i) => i.slug === v)?.slug ?? "";
  const [a, b] = [known(sp.a), known(sp.b)];

  let result: React.ReactNode = null;
  if (a && a === b) {
    result = <p className="empty">দুই পাশে একই ভার্সিটি। একটা বদলে দাও।</p>;
  } else if ((sp.a && !a) || (sp.b && !b)) {
    result = <p className="empty">লিংকের একটা ভার্সিটি আমাদের তালিকায় নেই। উপর থেকে বাছাই করো।</p>;
  } else if (a && b) {
    const [da, db] = await Promise.all([getInstitution(a), getInstitution(b)]);
    if (!da.ok || !db.ok || !da.data || !db.data) return <LoadError />;
    result = (
      <div className="card">
        <table className="compare">
          <caption className="sr-only">
            {da.data.inst.name_bn} ও {db.data.inst.name_bn}
          </caption>
          <thead>
            <tr>
              <td className="corner" />
              {[da.data, db.data].map(({ inst, cycles }) => {
                const cycle = newestActiveCycles(cycles).get(inst.id);
                return (
                  <th key={inst.slug} scope="col">
                    <Link href={`/u/${inst.slug}`} className="link">
                      {inst.name_bn}
                    </Link>
                    {cycle && isUnchecked(cycle) && <Unchecked />}
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {compareRows(da.data, db.data, dhakaToday(new Date())).map((r) => (
              <tr key={r.label}>
                <th scope="row">{r.label}</th>
                <td className="whitespace-pre-line">{r.a}</td>
                <td className="whitespace-pre-line">{r.b}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }

  return (
    <>
      <form action="/compare" className="card card-pad no-print mb-4">
        <div className="form-grid items-end">
          {([["a", "First university", a], ["b", "Second university", b]] as const).map(([name, label, value]) => (
            <div key={name} className="field">
              <label htmlFor={`cmp-${name}`}>{label}</label>
              <select id={`cmp-${name}`} name={name} defaultValue={value} key={value} required>
                <option value="">Select</option>
                {list.map((i) => (
                  <option key={i.slug} value={i.slug}>
                    {i.name_bn}
                  </option>
                ))}
              </select>
            </div>
          ))}
          <button type="submit" className="btn btn-primary">
            Compare
          </button>
        </div>
      </form>
      {result}
    </>
  );
}

export default function ComparePage(props: { searchParams: SearchParams }) {
  return (
    <PageGate page="/compare">
      <PageHead title="Compare" sub="দুই ভার্সিটির তারিখ, ফি আর নিয়ম পাশাপাশি।" />
      <Suspense fallback={<Loading />}>
        <Content searchParams={props.searchParams} />
      </Suspense>
    </PageGate>
  );
}
