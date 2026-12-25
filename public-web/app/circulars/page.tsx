import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { connection } from "next/server";
import { Search } from "lucide-react";
import { Ext, Loading, Logo, PageHead, Section } from "@/components/bits";
import { LoadError } from "@/components/empty-state";
import { PageGate } from "@/components/page-gate";
import { isBucket } from "@/lib/catalog";
import { cleanPage, PAGE_SIZE } from "@/lib/circulars";
import { getCirculars, getSeason } from "@/lib/data";
import { bnDigits, dhakaDateOf, formatDayBn } from "@/lib/dates";
import { logoFor } from "@/lib/logos";
import { newestActiveCycles, safeExternalUrl } from "@/lib/timeline";

export const metadata: Metadata = {
  title: "Circulars",
  description: "বিশ্ববিদ্যালয়ের অফিসিয়াল ভর্তি নোটিশ ও পোর্টালের লিংক।",
};

type SearchParams = Promise<Record<string, string | string[] | undefined>>;
const one = (v: string | string[] | undefined) => (typeof v === "string" ? v : undefined);

async function Content({ searchParams }: { searchParams: SearchParams }) {
  await connection();
  const [sp, season] = await Promise.all([searchParams, getSeason()]);
  if (!season.ok) return <LoadError />;
  const byId = new Map(season.data.institutions.map((i) => [i.id, i]));
  const list = season.data.institutions.filter((i) => !isBucket(i.slug));
  const uni = list.find((i) => i.slug === one(sp.uni)) ?? null;
  const q = (one(sp.q) ?? "").trim().slice(0, 60);
  const page = cleanPage(one(sp.page));
  const res = await getCirculars(page, uni?.id ?? null, q);
  if (!res.ok) return <LoadError />;
  const { items, total } = res.data;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const cycles = newestActiveCycles(season.data.cycles);
  const href = (n: number) =>
    `/circulars?${new URLSearchParams({ ...(uni && { uni: uni.slug }), ...(q && { q }), page: String(n) })}`;

  return (
    <>
      <form action="/circulars" className="card card-pad no-print">
        <div className="form-grid items-end">
          <div className="field">
            <label htmlFor="c-q">Notice title</label>
            <input id="c-q" type="search" name="q" defaultValue={q} maxLength={60} placeholder="যেমন ভর্তি বিজ্ঞপ্তি" />
          </div>
          <div className="field">
            <label htmlFor="c-uni">University</label>
            <select id="c-uni" name="uni" defaultValue={uni?.slug ?? ""}>
              <option value="">All universities</option>
              {list.map((i) => (
                <option key={i.slug} value={i.slug}>
                  {i.name_bn}
                </option>
              ))}
            </select>
          </div>
          <button type="submit" className="btn btn-primary">
            <Search aria-hidden="true" />
            Search
          </button>
        </div>
      </form>

      <Section title={`Notices (${bnDigits(total)})`}>
        {items.length ? (
          <ul className="list card">
            {items.map((d) => {
              const link = safeExternalUrl(d.url);
              const day = dhakaDateOf(d.published_at);
              const inst = byId.get(d.institution_id);
              return (
                <li key={d.id} className="list-row">
                  <div className="list-main">
                    {link ? <Ext href={link}>{d.title ?? "নোটিশ"}</Ext> : <p className="list-title">{d.title ?? "নোটিশ"}</p>}
                    <p className="list-sub">{[inst?.name_bn, day && formatDayBn(day).full].filter(Boolean).join(", ")}</p>
                  </div>
                </li>
              );
            })}
          </ul>
        ) : total > 0 ? (
          <p className="empty">
            এই পাতায় কিছু নেই।{" "}
            <Link href={href(1)} className="link">
              First page
            </Link>
          </p>
        ) : (
          <p className="empty">কোনো নোটিশ মেলেনি। নিচের অফিসিয়াল সাইটে খুঁজে দেখো।</p>
        )}
        {pages > 1 && page <= pages && (
          <nav aria-label="Pages" className="mt-3 flex items-center gap-3">
            {page > 1 && (
              <Link href={href(page - 1)} className="btn">
                Previous
              </Link>
            )}
            <span className="muted">
              Page {bnDigits(page)} of {bnDigits(pages)}
            </span>
            {page < pages && (
              <Link href={href(page + 1)} className="btn">
                Next
              </Link>
            )}
          </nav>
        )}
      </Section>

      <Section title="Official sites & portals">
        <ul className="list card">
          {(uni ? [uni] : list).map((i) => {
            const site = safeExternalUrl(i.official_url);
            const apply = safeExternalUrl(cycles.get(i.id)?.apply_url);
            return (
              <li key={i.slug} className="list-row flex-wrap">
                <Logo src={logoFor(i)} name={i.short ?? i.name_bn} size="sm" />
                <Link href={`/u/${i.slug}`} className="list-main list-title flex min-h-11 items-center hover:underline">
                  {i.name_bn}
                </Link>
                <span className="flex flex-wrap gap-x-4">
                  {site && <Ext href={site}>Website</Ext>}
                  {apply && <Ext href={apply}>Admission portal</Ext>}
                  {!site && !apply && <span className="muted">লিংক জানা নেই</span>}
                </span>
              </li>
            );
          })}
        </ul>
      </Section>
    </>
  );
}

export default function CircularsPage(props: { searchParams: SearchParams }) {
  return (
    <PageGate page="/circulars">
      <PageHead title="Circulars" sub="নতুন নোটিশ এখানে জমা হয়। পুরোনো নোটিশ ভার্সিটির নিজের সাইটে আছে, লিংক নিচে।" />
      <Suspense fallback={<Loading />}>
        <Content searchParams={props.searchParams} />
      </Suspense>
    </PageGate>
  );
}
