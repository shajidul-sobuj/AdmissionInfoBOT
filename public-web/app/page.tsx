import Link from "next/link";
import { Suspense } from "react";
import { connection } from "next/server";
import { IfOn } from "@/components/app-context";
import { Ext, Loading, Logo, Section, Ticket } from "@/components/bits";
import { LoadError } from "@/components/empty-state";
import { StaleNote } from "@/components/stale-note";
import { ADMISSION_TOOLS, ToolGrid } from "@/components/tool-grid";
import { HomeView } from "@/components/home/home-view";
import { buildUnis, isBucket, latestNotices, nearestExams } from "@/lib/catalog";
import { getSeason, getUpdates } from "@/lib/data";
import { dhakaToday, formatDayBn, formatTimeBn } from "@/lib/dates";
import { eventLabel } from "@/lib/labels";
import { logoFor } from "@/lib/logos";
import { postPlainText } from "@/lib/post-text";
import { buildTimeline } from "@/lib/timeline";
import { buildUpdateFeed, type UpdateItem } from "@/lib/updates";

/** One line for an update; a channel post is shown by its first line. */
function updateTitle(item: UpdateItem): string {
  return item.kind === "post" ? (postPlainText(item.text).trim().split("\n")[0] ?? "") : item.title;
}

async function Overview() {
  // "Today" must be read per request, never inside a cached function.
  await connection();
  const [season, updates] = await Promise.all([getSeason(), getUpdates()]);
  if (!season.ok) return <LoadError />;
  const today = dhakaToday(new Date());
  const near = nearestExams(buildTimeline(season.data, today).upcoming.flatMap((g) => g.rows), today);
  const feed = updates.ok ? buildUpdateFeed(updates.data, season.data).slice(0, 5) : null;
  const updated = feed?.find((i) => i.date && i.date <= today)?.date ?? null;

  return (
    <>
      <StaleNote today={today} />
      <HomeView
        unis={buildUnis(season.data, today)}
        notices={updates.ok ? latestNotices(updates.data.documents, season.data.institutions, today) : {}}
        today={today}
        updated={updated}
        week={near.week ? near.rows.length : 0}
        examsToday={near.today}
      >
        <IfOn part="home:exams">
          <Section title={near.week ? "Exams this week" : "Upcoming exams"} link={{ href: "/timeline", label: "All dates" }}>
            {near.rows.length ? (
              <div className="tickets">
                {near.rows.map((r) => (
                  <Ticket
                    key={r.event.id}
                    href={isBucket(r.inst.slug) ? "/timeline" : `/u/${r.inst.slug}`}
                    iso={r.event.date!}
                    title={r.inst.short ?? r.inst.name_bn}
                    logo={<Logo src={logoFor(r.inst)} name={r.inst.short ?? r.inst.name_bn} size="sm" />}
                    meta={
                      <>
                        <span>{r.unit?.name_bn ?? eventLabel("exam")}</span>
                        <span>{formatTimeBn(r.event.time_text)}</span>
                      </>
                    }
                  />
                ))}
              </div>
            ) : (
              <p className="empty">সামনে কোনো পরীক্ষার তারিখ নেই। ঘোষণা হলে এখানে দেখাবে।</p>
            )}
          </Section>
        </IfOn>
      </HomeView>

      <IfOn part="home:updates">
        <Section title="Latest updates" link={{ href: "/updates", label: "All updates" }}>
          {!feed ? (
            <LoadError />
          ) : feed.length ? (
            <ul className="list card">
              {feed.map((item) => (
                <li key={item.key} className="list-row">
                  <div className="list-main">
                    {item.kind === "notice" ? (
                      <Ext href={item.href}>{item.title}</Ext>
                    ) : (
                      <Link href="/updates" className="list-title hover:underline">
                        {updateTitle(item)}
                      </Link>
                    )}
                    {item.date && <p className="list-sub">{formatDayBn(item.date).full}</p>}
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="empty">এখনো কোনো আপডেট নেই। নতুন নোটিশ এলে এখানে দেখাবে।</p>
          )}
        </Section>
      </IfOn>

      <IfOn part="home:tools">
        <Section title="Tools" link={{ href: "/tools", label: "All tools" }}>
          <ToolGrid tools={ADMISSION_TOOLS.slice(1, 7)} />
        </Section>
      </IfOn>
    </>
  );
}

export default function HomePage() {
  return (
    <Suspense fallback={<Loading />}>
      <Overview />
    </Suspense>
  );
}
