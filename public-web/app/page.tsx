import { Suspense } from "react";
import { connection } from "next/server";
import { EmptyState, LoadError } from "@/components/empty-state";
import { TimelineRowItem } from "@/components/timeline-list";
import { getSeason, getUpdates } from "@/lib/data";
import { bnDigits, daysUntil, dhakaToday, formatDayBn } from "@/lib/dates";
import { EVENT_GROUPS } from "@/lib/labels";
import { buildTimeline, type TimelineRow } from "@/lib/timeline";

const APPLICATION_TYPES = EVENT_GROUPS[0].types as readonly string[];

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
            <ul>
              {updates.data.documents.slice(0, 5).map((d) => (
                <li key={d.id} className="border-b border-rule py-3">
                  <a
                    href={d.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="font-semibold text-brand underline underline-offset-2"
                  >
                    {d.title ?? "নোটিশ"}
                  </a>
                  {d.published_at && (
                    <p className="text-sm text-muted">{formatDayBn(d.published_at.slice(0, 10)).full}</p>
                  )}
                </li>
              ))}
            </ul>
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
  const { upcoming } = buildTimeline(data, today);
  const rows = upcoming.flatMap((g) => g.rows);

  const applying = rows.filter(
    (r) =>
      APPLICATION_TYPES.includes(r.event.event_type) &&
      (r.status === "running" ||
        r.status === "last_day" ||
        (r.status === "today" && r.event.event_type === "application_deadline")),
  );
  const soon = rows.filter(
    (r) =>
      !applying.includes(r) &&
      (r.status === "today" || r.status === "upcoming") &&
      daysUntil(r.event.date!, today) <= 7,
  );
  // Task 7 will put saved universities first; for now any next exam.
  const nextExam = rows.find((r) => r.event.event_type === "exam" && r.status !== "running");
  const examDays = nextExam ? daysUntil(nextExam.event.date!, today) : null;

  return (
    <>
      <Block title="পরীক্ষার কাউন্টডাউন">
        {nextExam && examDays !== null ? (
          <div className="border-b border-rule py-4">
            <p className="font-date text-5xl leading-tight">
              {examDays === 0 ? "আজ" : bnDigits(examDays)}
              {examDays > 0 && <span className="ml-2 font-sans text-lg font-normal">দিন বাকি</span>}
            </p>
            <p className="font-semibold">
              {nextExam.inst.short ?? nextExam.inst.name_bn} · ভর্তি পরীক্ষা
            </p>
            <p className="text-sm text-muted">
              {formatDayBn(nextExam.event.date!).full}, {formatDayBn(nextExam.event.date!).weekday}
            </p>
          </div>
        ) : (
          <EmptyState title="কোনো পরীক্ষার তারিখ নেই" body="পরীক্ষার তারিখ যাচাই হলে এখানে কাউন্টডাউন দেখা যাবে।" />
        )}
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
