import Link from "next/link";
import { Suspense } from "react";
import { connection } from "next/server";
import { EmptyState, LoadError } from "@/components/empty-state";
import { ExamCountdown } from "@/components/exam-countdown";
import { TimelineRowItem } from "@/components/timeline-list";
import { getSeason, getUpdates } from "@/lib/data";
import { daysUntil, dhakaDateOf, dhakaToday, formatDayBn } from "@/lib/dates";
import { selectApplying, selectExams } from "@/lib/home";
import { buildTimeline, safeExternalUrl, type TimelineRow } from "@/lib/timeline";

function Block({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="mt-8">
      <h2 className="mb-1 text-2xl font-bold">{title}</h2>
      {children}
    </section>
  );
}

function RowList({ rows, today, showDays }: { rows: TimelineRow[]; today: string; showDays?: boolean }) {
  return (
    <ul>
      {rows.map((r) => (
        <TimelineRowItem key={r.event.id} row={r} today={today} showDays={showDays} />
      ))}
    </ul>
  );
}

function NoticeLink({ url, title }: { url: string | null; title: string | null }) {
  const label = title?.trim() || "নোটিশ";
  const href = safeExternalUrl(url);
  if (!href) return <p className="font-semibold">{label}</p>;
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex min-h-11 items-center font-semibold text-brand underline underline-offset-2"
    >
      {label}
    </a>
  );
}

async function Overview() {
  // "Today" must be read per request, never inside a cached function.
  await connection();
  const [season, updates] = await Promise.all([getSeason(), getUpdates()]);
  const today = dhakaToday(new Date());
  const t = formatDayBn(today);

  return (
    <>
      <p className="mt-1 text-lg text-muted">
        আজ {t.weekday}, {t.full}
      </p>
      {season.ok ? <SeasonBlocks data={season.data} today={today} /> : <div className="mt-8"><LoadError /></div>}
      <Block title="সর্বশেষ আপডেট">
        {updates.ok ? (
          updates.data.documents.length > 0 ? (
            <>
            <ul>
              {updates.data.documents.slice(0, 5).map((d) => (
                <li key={d.id} className="border-b border-rule py-1">
                  <NoticeLink url={d.url} title={d.title} />
                  {dhakaDateOf(d.published_at) && (
                    <p className="text-sm text-muted">{formatDayBn(dhakaDateOf(d.published_at)!).full}</p>
                  )}
                </li>
              ))}
            </ul>
            <Link href="/updates" className="inline-flex min-h-11 items-center font-semibold text-brand underline underline-offset-4">
              সব আপডেট দেখুন
            </Link>
            </>
          ) : (
            <EmptyState title="এখনো কোনো আপডেট নেই" body="নতুন নোটিশ এলে এখানে দেখা যাবে। সবার আগে পেতে চ্যানেলে থাকুন।" />
          )
        ) : (
          <LoadError />
        )}
      </Block>
    </>
  );
}

function SeasonBlocks({
  data,
  today,
}: {
  data: Parameters<typeof buildTimeline>[0];
  today: string;
}) {
  const { past, upcoming } = buildTimeline(data, today);
  const rows = upcoming.flatMap((g) => g.rows);
  const applying = selectApplying([...past, ...upcoming].flatMap((g) => g.rows), today);
  const soon = rows.filter(
    (r) =>
      !applying.includes(r) &&
      (r.status === "today" || r.status === "upcoming") &&
      daysUntil(r.event.date!, today) <= 7,
  );
  const exams = selectExams([...past, ...upcoming].flatMap((g) => g.rows));

  return (
    <>
      <Block title="পরীক্ষার কাউন্টডাউন">
        <ExamCountdown exams={exams} today={today} />
      </Block>
      <Block title="আবেদন চলছে">
        {applying.length > 0 ? (
          <RowList rows={applying} today={today} showDays />
        ) : (
          <EmptyState title="এখন কোনো আবেদন চলছে না" body="আবেদন শুরু হলে এখানে শেষ তারিখসহ দেখা যাবে।" />
        )}
      </Block>
      <Block title="আগামী ৭ দিন">
        {soon.length > 0 ? (
          <RowList rows={soon} today={today} />
        ) : (
          <EmptyState title="আগামী ৭ দিনে কিছু নেই" body="নতুন তারিখ যোগ হলে এখানে দেখা যাবে।" />
        )}
      </Block>
    </>
  );
}

export default function HomePage() {
  return (
    <main>
      <h1 className="text-3xl font-bold">ভর্তি তথ্য লাগবে</h1>
      <Suspense fallback={<p className="mt-2 text-muted">লোড হচ্ছে…</p>}>
        <Overview />
      </Suspense>
    </main>
  );
}
