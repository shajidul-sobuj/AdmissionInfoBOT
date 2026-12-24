import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { connection } from "next/server";
import { Check, ExternalLink } from "lucide-react";
import { EmptyState, LoadError } from "@/components/empty-state";
import { SaveButton } from "@/components/save-button";
import { getInstitution, type InstitutionDetail } from "@/lib/data";
import { bnDigits, dhakaDateOf, dhakaToday, formatDayBn, STATUS_LABELS } from "@/lib/dates";
import { CATEGORY_LABELS, EVENT_GROUPS, eventLabel } from "@/lib/labels";
import { localLogo } from "@/lib/logos";
import { buildTimeline, newestActiveCycles, safeExternalUrl, type TimelineRow } from "@/lib/timeline";

type Params = Promise<{ slug: string }>;

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { slug } = await params;
  const res = await getInstitution(slug);
  if (!res.ok || !res.data) return { title: "ভার্সিটি · ভর্তি তথ্য লাগবে" };
  const { inst } = res.data;
  const name = inst.short ? `${inst.name_bn} (${inst.short})` : inst.name_bn;
  return {
    title: `${name} ভর্তি তথ্য · ভর্তি তথ্য লাগবে`,
    description: `${inst.name_bn}-এর ভর্তির যাচাইকৃত তারিখ, আবেদনের ফি, পরীক্ষার নিয়ম ও অফিসিয়াল লিংক।`,
  };
}

const FACTS: { key: "application_fee_bn" | "exam_pattern_bn" | "negative_marking_bn" | "second_time_bn" | "exam_centers_bn"; label: string }[] = [
  { key: "application_fee_bn", label: "আবেদন ফি" },
  { key: "exam_pattern_bn", label: "পরীক্ষার ধরন" },
  { key: "negative_marking_bn", label: "নেগেটিভ মার্কিং" },
  { key: "second_time_bn", label: "দ্বিতীয়বার সুযোগ" },
  { key: "exam_centers_bn", label: "পরীক্ষাকেন্দ্র" },
];

function ExtLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex min-h-11 items-center gap-1 text-brand underline underline-offset-2"
    >
      {children}
      <ExternalLink size={14} aria-hidden="true" />
    </a>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="mt-8">
      <h2 className="mb-2 text-2xl font-bold">{title}</h2>
      {children}
    </section>
  );
}

function Steps({ rows }: { rows: TimelineRow[] }) {
  return (
    <ol className="flex items-start" aria-label="ভর্তির ধাপ">
      {EVENT_GROUPS.map((g, i) => {
        const done = rows.some(
          (r) => (g.types as readonly string[]).includes(r.event.event_type) && r.status !== "upcoming",
        );
        return (
          <li key={g.key} className="flex min-w-0 flex-1 flex-col items-start gap-1">
            <div className="flex w-full items-center">
              <span
                className={`flex size-7 shrink-0 items-center justify-center rounded-full border ${
                  done ? "border-brand bg-brand text-surface" : "border-rule text-muted"
                }`}
              >
                {done ? <Check size={16} aria-hidden="true" /> : <span aria-hidden="true" className="text-sm">{bnDigits(i + 1)}</span>}
              </span>
              {i < EVENT_GROUPS.length - 1 && <span aria-hidden="true" className={`mx-1 h-0.5 flex-1 ${done ? "bg-brand" : "bg-rule"}`} />}
            </div>
            <span className={`text-sm ${done ? "font-semibold" : "text-muted"}`}>
              {g.label}
              <span className="sr-only">{done ? " — হয়েছে বা চলছে" : " — এখনো হয়নি"}</span>
            </span>
          </li>
        );
      })}
    </ol>
  );
}

function EventLine({ row }: { row: TimelineRow }) {
  const { event, status, source } = row;
  const d = formatDayBn(event.date!);
  const end = event.end_date && event.end_date !== event.date ? formatDayBn(event.end_date) : null;
  const hot = status === "today" || status === "last_day";
  return (
    <li className="border-b border-rule py-2">
      <p>
        <span className="font-semibold">{eventLabel(event.event_type)}</span>
        {" · "}
        {d.day} {d.month}
        {end && ` – ${end.day} ${end.month}`}
        {event.time_text && ` · ${event.time_text}`}
        {status !== "upcoming" && (
          <span className={`ml-2 text-sm ${hot ? "font-semibold text-danger" : "text-muted"}`}>{STATUS_LABELS[status]}</span>
        )}
      </p>
      {source &&
        (source.href ? (
          <ExtLink href={source.href}>{source.label}</ExtLink>
        ) : (
          <p className="text-sm text-muted">{source.label}</p>
        ))}
    </li>
  );
}

function verifiedDate(iso: string | null): string | null {
  if (!iso) return null;
  const t = new Date(iso);
  return Number.isNaN(t.getTime()) ? null : formatDayBn(dhakaToday(t)).full;
}

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;
const valueText = (v: string | null) => (v === null ? "—" : ISO_DATE.test(v) ? formatDayBn(v).full : v);

function Page({ data, today }: { data: InstitutionDetail; today: string }) {
  const { inst, cycles, units, events, changes, documents } = data;
  const cycle = newestActiveCycles(cycles).get(inst.id) ?? null;
  const { past, upcoming } = buildTimeline(
    { institutions: [inst], cycles, units, events, changes },
    today,
  );
  const rows = [...past, ...upcoming].flatMap((g) => g.rows);
  const official = safeExternalUrl(inst.official_url);
  const logo = localLogo(inst.logo_url);
  const cycleUnits = cycle ? units.filter((u) => u.cycle_id === cycle.id) : [];
  const general = rows.filter((r) => r.unit === null);

  const links: [string, string][] = [];
  if (cycle) {
    for (const [label, url] of [
      ["আবেদনের লিংক", cycle.apply_url],
      ["প্রবেশপত্রের লিংক", cycle.admit_url],
      ["ফলাফলের লিংক", cycle.result_url],
    ] as const) {
      const href = safeExternalUrl(url);
      if (href) links.push([label, href]);
    }
  }
  if (official) links.push(["অফিসিয়াল সাইট", official]);

  const eventById = new Map(events.map((e) => [e.id, e]));
  const recent = changes
    .filter((c) => c.entity === "timeline_event" && (c.field === "date" || c.field === "end_date") && eventById.has(c.entity_id))
    .slice(0, 8);

  const verified = cycle ? verifiedDate(cycle.verified_at) : null;

  return (
    <>
      <header className="flex items-start gap-3">
        {logo ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={logo} alt="" width={56} height={56} className="size-14 shrink-0 rounded object-contain" />
        ) : (
          <span aria-hidden="true" className="size-14 shrink-0 rounded border border-rule" />
        )}
        <div className="min-w-0 flex-1">
          <h1 className="text-3xl font-bold leading-tight">
            {inst.name_bn}
            {inst.short && <span className="font-normal text-muted"> ({inst.short})</span>}
          </h1>
          {inst.name_en && <p className="text-muted">{inst.name_en}</p>}
          <p className="text-sm text-muted">
            {inst.category && CATEGORY_LABELS[inst.category]}
            {cycle && ` · সেশন ${bnDigits(cycle.session)}`}
          </p>
          {official && <ExtLink href={official}>অফিসিয়াল সাইট</ExtLink>}
        </div>
        <SaveButton slug={inst.slug} name={inst.short ?? inst.name_bn} showLabel />
      </header>

      {!cycle ? (
        <div className="mt-8">
          <EmptyState
            title="এই ভার্সিটির চলতি ভর্তির তথ্য এখনো আসেনি"
            body="যাচাইকৃত তারিখ ও তথ্য যোগ হলে এখানে দেখা যাবে। নতুন খবর সবার আগে চ্যানেলে।"
          />
        </div>
      ) : (
        <>
          <div className="mt-6">
            <Steps rows={rows} />
          </div>

          <Section title="তারিখ">
            {rows.length === 0 ? (
              <EmptyState
                title="এখনো কোনো তারিখ যাচাই হয়নি"
                body="যাচাইকৃত তারিখ যোগ হলে এখানে দেখা যাবে। নতুন খবর সবার আগে চ্যানেলে।"
              />
            ) : (
              <>
                {general.length > 0 && <ul>{general.map((r) => <EventLine key={r.event.id} row={r} />)}</ul>}
                {cycleUnits.map((u) => {
                  const mine = rows.filter((r) => r.unit?.id === u.id);
                  if (mine.length === 0) return null;
                  return (
                    <div key={u.id} className="mt-4">
                      <h3 className="text-lg font-semibold">{u.name_bn}</h3>
                      <ul>{mine.map((r) => <EventLine key={r.event.id} row={r} />)}</ul>
                    </div>
                  );
                })}
              </>
            )}
          </Section>

          <Section title="আবেদন ও পরীক্ষার তথ্য">
            <dl>
              {FACTS.map((f) => {
                const value = cycle[f.key]?.trim();
                return (
                  <div key={f.key} className="border-b border-rule py-2">
                    <dt className="text-sm text-muted">{f.label}</dt>
                    <dd>
                      {value ? (
                        <>
                          <span className="whitespace-pre-line">{value}</span>
                          <span className="block text-sm text-muted">
                            {verified ? `যাচাই: ${verified}` : "যাচাইয়ের তারিখ জানা নেই"}
                          </span>
                          {official && <ExtLink href={official}>অফিসিয়াল সাইট</ExtLink>}
                        </>
                      ) : (
                        <span className="text-muted">এখনো আসেনি</span>
                      )}
                    </dd>
                  </div>
                );
              })}
            </dl>
          </Section>
        </>
      )}

      {links.length > 0 && (
        <Section title="অফিসিয়াল লিংক">
          <ul>
            {links.map(([label, href]) => (
              <li key={label} className="border-b border-rule">
                <ExtLink href={href}>{label}</ExtLink>
              </li>
            ))}
          </ul>
        </Section>
      )}

      <Section title="সাম্প্রতিক পরিবর্তন">
        {recent.length === 0 ? (
          <p className="text-muted">এখনো কোনো তারিখ বদলায়নি।</p>
        ) : (
          <ul>
            {recent.map((c) => (
              <li key={c.id} className="border-b border-rule py-2">
                <p className="font-semibold">
                  {eventLabel(eventById.get(c.entity_id)!.event_type)} · {c.field === "date" ? "তারিখ" : "শেষ তারিখ"}
                </p>
                <p className="text-muted">
                  <del>{valueText(c.old_value)}</del> → {valueText(c.new_value)}
                </p>
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section title="অফিসিয়াল নোটিশ">
        {documents.length === 0 ? (
          <EmptyState
            title="এখনো কোনো নোটিশ আসেনি"
            body="নতুন নোটিশ এলে এখানে দেখা যাবে। নতুন খবর সবার আগে চ্যানেলে।"
          />
        ) : (
          <ul>
            {documents.slice(0, 10).map((d) => {
              const href = safeExternalUrl(d.url);
              return (
                <li key={d.id} className="border-b border-rule py-1">
                  {href ? <ExtLink href={href}>{d.title ?? "নোটিশ"}</ExtLink> : <p>{d.title ?? "নোটিশ"}</p>}
                  {dhakaDateOf(d.published_at) && <p className="text-sm text-muted">{formatDayBn(dhakaDateOf(d.published_at)!).full}</p>}
                </li>
              );
            })}
          </ul>
        )}
      </Section>

      <p className="mt-8">
        <Link href="/universities" className="inline-flex min-h-11 items-center text-brand underline underline-offset-4">
          সব ভার্সিটি
        </Link>
      </p>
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
    <main>
      <Suspense fallback={<p className="text-muted">লোড হচ্ছে…</p>}>
        <Content params={props.params} />
      </Suspense>
    </main>
  );
}
