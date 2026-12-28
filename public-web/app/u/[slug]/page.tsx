import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { connection } from "next/server";
import { ArrowLeft, Check } from "lucide-react";
import { Ext, Loading, Logo, Section } from "@/components/bits";
import { StaleNote } from "@/components/stale-note";
import { LoadError } from "@/components/empty-state";
import { Change } from "@/components/change";
import { HeaderActions } from "@/components/uni/header-actions";
import { UnitList } from "@/components/uni/unit-list";
import { TimelineRowItem } from "@/components/timeline-list";
import { buildUnis } from "@/lib/catalog";
import { getInstitution, type InstitutionDetail } from "@/lib/data";
import { isUnchecked } from "@/lib/facts";
import { bnDigits, dhakaDateOf, dhakaToday, formatDayBn, rangeBn } from "@/lib/dates";
import { CATEGORY_LABELS, eventLabel } from "@/lib/labels";
import { buildSteps, type Step } from "@/lib/steps";
import { buildTimeline, newestActiveCycles, safeExternalUrl } from "@/lib/timeline";

type Params = Promise<{ slug: string }>;

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { slug } = await params;
  const res = await getInstitution(slug);
  if (!res.ok || !res.data) return { title: "Universities" };
  const { inst } = res.data;
  return {
    title: `${inst.short ? `${inst.name_bn} (${inst.short})` : inst.name_bn} ভর্তি তথ্য`,
    description: `${inst.name_bn}-এর ভর্তির তারিখ, আবেদনের যোগ্যতা, ফি, পরীক্ষার নিয়ম ও অফিসিয়াল লিংক।`,
  };
}

const FACTS = [
  { key: "application_fee_bn", label: "Application fee" },
  { key: "second_time_bn", label: "Second time" },
  { key: "negative_marking_bn", label: "Negative marking" },
  { key: "exam_centers_bn", label: "Exam centres" },
  { key: "exam_pattern_bn", label: "Exam pattern" },
] as const;

const STATE_TEXT: Record<Step["state"], string> = {
  done: "শেষ",
  now: "এখন চলছে",
  next: "সামনে",
  missing: "তারিখ এখনো আসেনি",
};
/** An opening day that has passed means "open", not "over". */
function stateText(s: Step): string {
  const last = s.dates.at(-1);
  if (s.state === "done" && last?.end === null) {
    if (s.key === "start" || s.key === "admit") return "শুরু হয়েছে";
    if (s.key === "result") return "তারিখ পেরিয়েছে";
  }
  return STATE_TEXT[s.state];
}

const LINK_TEXT: Partial<Record<Step["key"], string>> = {
  deadline: "Apply",
  admit: "Download admit card",
  result: "See result",
};

function Journey({ steps }: { steps: Step[] }) {
  return (
    <ol className="journey card card-pad">
      {steps.map((s, i) => (
        <li key={s.key} className={s.state}>
          <span className="j-dot" aria-hidden="true">
            {s.state === "done" ? <Check /> : bnDigits(i + 1)}
          </span>
          <div>
            <p className="j-title">{s.label}</p>
            <p className="j-when">
              {s.dates.length ? `${s.dates.map((d) => rangeBn(d.date, d.end)).join(", ")} (${stateText(s)})` : STATE_TEXT.missing}
            </p>
            {s.link && LINK_TEXT[s.key] && <Ext href={s.link}>{LINK_TEXT[s.key]}</Ext>}
          </div>
        </li>
      ))}
    </ol>
  );
}

function Page({ data, today }: { data: InstitutionDetail; today: string }) {
  const { inst, cycles, units, events, changes, documents } = data;
  const season = { institutions: [inst], cycles, units, events, changes };
  const uni = buildUnis(season, today)[0];
  if (!uni) notFound(); // a registry bucket such as "other", not a university
  const cycle = newestActiveCycles(cycles).get(inst.id) ?? null;
  const { past, upcoming } = buildTimeline(season, today);
  const rows = [...past, ...upcoming].flatMap((g) => g.rows);
  const official = safeExternalUrl(inst.official_url);
  const cycleUnits = cycle ? units.filter((u) => u.cycle_id === cycle.id) : [];
  const eventById = new Map(events.map((e) => [e.id, e]));
  const recent = changes
    .filter((c) => c.entity === "timeline_event" && (c.field === "date" || c.field === "end_date") && eventById.has(c.entity_id))
    .slice(0, 8);
  const verified = cycle && dhakaDateOf(cycle.verified_at);
  const unchecked = cycle !== null && isUnchecked(cycle);
  const notice = safeExternalUrl(cycle?.facts_url);
  const source = (
    <div className="mt-3 flex flex-wrap items-center gap-x-5">
      <span className="muted">
        {unchecked
          ? "অফিসিয়াল বিজ্ঞপ্তির সাথে মেলানো হয়নি"
          : notice
            ? "অফিসিয়াল বিজ্ঞপ্তির সাথে মেলানো হয়েছে"
            : verified
              ? `যাচাই করা হয়েছে ${formatDayBn(verified).full}`
              : "যাচাইয়ের তারিখ জানা নেই"}
      </span>
      {notice ? <Ext href={notice}>Official notice</Ext> : official && <Ext href={official}>Official site</Ext>}
    </div>
  );

  return (
    <>
      <StaleNote today={today} />
      <Link href="/universities" className="back-link min-h-11">
        <ArrowLeft size={18} aria-hidden="true" />
        All universities
      </Link>
      <header>
        <div className="uni-hero">
          <Logo src={uni.logo} name={inst.short ?? inst.name_bn} size="xl" />
          <div className="min-w-0 flex-1">
            <h1>
              {inst.name_bn}
              {inst.short && ` (${inst.short})`}
            </h1>
            {inst.name_en && <p className="muted">{inst.name_en}</p>}
            <p className="muted">
              {[inst.category && CATEGORY_LABELS[inst.category], cycle && `Session ${bnDigits(cycle.session)}`].filter(Boolean).join(", ")}
            </p>
            {official && <Ext href={official}>Official site</Ext>}
          </div>
        </div>
        <HeaderActions uni={uni} today={today} />
      </header>

      {unchecked && (
        <div role="note" className="clash warn mt-4">
          <div>
            <b>এই তথ্য এখনো অফিসিয়াল বিজ্ঞপ্তির সাথে মেলানো হয়নি</b>
            <p>তারিখ, ফি, যোগ্যতা বা পরীক্ষার নিয়মে ভুল থাকতে পারে। আবেদনের আগে অফিসিয়াল সাইটে মিলিয়ে নাও।</p>
          </div>
        </div>
      )}

      {!cycle ? (
        <p className="empty mt-4">
          <strong>এ বছরের ভর্তির তথ্য এখনো আসেনি</strong>
          বিজ্ঞপ্তি এলে তারিখ আর নিয়ম এখানে দেখাবে। সেভ করে রাখলে তোমার রুটিনেও যোগ হবে।
        </p>
      ) : (
        <>
          <Section title="Admission steps">
            <Journey steps={buildSteps(rows, cycle, today)} />
          </Section>

          <Section title="Eligibility & units" id="eligibility">
            <UnitList uni={uni} units={cycleUnits.map((u) => ({ code: u.code, name: u.name_bn }))} />
            <div className="fact mt-3">
              <h3 className="fact-k">বিজ্ঞপ্তিতে যা লেখা</h3>
              <p className="max-w-prose whitespace-pre-line">{cycle.eligibility_bn?.trim() || "এখনো আসেনি"}</p>
            </div>
            {source}
          </Section>

          <Section title="Fees & exam rules">
            <dl className="facts">
              {FACTS.map((f) => (
                <div key={f.key} className={`fact ${f.key === "exam_pattern_bn" ? "wide" : ""}`}>
                  <dt className="fact-k">{f.label}</dt>
                  <dd className="whitespace-pre-line">{cycle[f.key]?.trim() || <span className="muted">এখনো আসেনি</span>}</dd>
                </div>
              ))}
            </dl>
            {source}
          </Section>

          {rows.length > 0 && (
            <Section title="All dates">
              <ul className="stack">
                {rows.map((r) => (
                  <TimelineRowItem key={r.event.id} row={r} today={today} own />
                ))}
              </ul>
            </Section>
          )}
        </>
      )}

      {recent.length > 0 && (
        <Section title="Changed dates">
          <ul className="list card">
            {recent.map((c) => (
              <li key={c.id} className="list-row">
                <div className="list-main">
                  <p className="list-title">
                    {eventLabel(eventById.get(c.entity_id)!.event_type)}
                    {c.field === "end_date" && " (শেষ তারিখ)"}
                  </p>
                  <Change from={c.old_value} to={c.new_value} />
                </div>
              </li>
            ))}
          </ul>
        </Section>
      )}

      <Section title="Official notices" link={{ href: "/circulars", label: "All notices" }}>
        {documents.length === 0 ? (
          <p className="empty">এই সাইটে এখনো কোনো নোটিশ যোগ হয়নি।{official && " পুরোনো নোটিশ অফিসিয়াল সাইটে আছে।"}</p>
        ) : (
          <ul className="list card">
            {documents.slice(0, 10).map((d) => {
              const href = safeExternalUrl(d.url);
              const day = dhakaDateOf(d.published_at);
              return (
                <li key={d.id} className="list-row">
                  <div className="list-main">
                    {href ? <Ext href={href}>{d.title ?? "নোটিশ"}</Ext> : <p className="list-title">{d.title ?? "নোটিশ"}</p>}
                    {day && <p className="list-sub">{formatDayBn(day).full}</p>}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </Section>
    </>
  );
}

async function Content({ params }: { params: Params }) {
  // "Today" must be read per request, never inside a cached function.
  await connection();
  const { slug } = await params;
  const res = await getInstitution(slug);
  if (!res.ok) return <LoadError />;
  if (!res.data) notFound();
  return <Page data={res.data} today={dhakaToday(new Date())} />;
}

export default function UniversityPage(props: { params: Params }) {
  return (
    <Suspense fallback={<Loading />}>
      <Content params={props.params} />
    </Suspense>
  );
}
