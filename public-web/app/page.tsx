import Link from "next/link";
import { Suspense } from "react";
import { connection } from "next/server";
import { Calculator, FileText, ImageDown, ListChecks, Scale, Timer } from "lucide-react";
import { Ext, Loading, Logo, Section, Ticket } from "@/components/bits";
import { LoadError } from "@/components/empty-state";
import { StaleNote } from "@/components/stale-note";
import { HomeView } from "@/components/home/home-view";
import { buildUnis, isBucket, latestNotices, nearestExams } from "@/lib/catalog";
import { getSeason, getUpdates } from "@/lib/data";
import { dhakaToday, formatDayBn, formatTimeBn } from "@/lib/dates";
import { eventLabel } from "@/lib/labels";
import { logoFor } from "@/lib/logos";
import { postPlainText } from "@/lib/post-text";
import { buildTimeline } from "@/lib/timeline";
import { buildUpdateFeed, type UpdateItem } from "@/lib/updates";

const TOOLS = [
  { href: "/tools#merit", title: "মেরিট স্কোর", text: "জিপিএ থেকে মোট নম্বর", Icon: Calculator },
  { href: "/compare", title: "তুলনা", text: "দুই ভার্সিটি পাশাপাশি", Icon: Scale },
  { href: "/tools#photo", title: "ছবি রিসাইজ", text: "আবেদনের মাপে ছবি ও স্বাক্ষর", Icon: ImageDown },
  { href: "/circulars", title: "সার্কুলার", text: "অফিসিয়াল নোটিশ খোঁজো", Icon: FileText },
  { href: "/tools#timer", title: "ফোকাস টাইমার", text: "২৫ মিনিট পড়া, ৫ মিনিট বিরতি", Icon: Timer },
  { href: "/tools#syllabus", title: "সিলেবাস", text: "কতটুকু পড়া হলো", Icon: ListChecks },
];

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
        <Section title={near.week ? "এই সপ্তাহের পরীক্ষা" : "সামনের পরীক্ষা"} link={{ href: "/timeline", label: "সব তারিখ" }}>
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
      </HomeView>

      <Section title="সর্বশেষ আপডেট" link={{ href: "/updates", label: "সব আপডেট" }}>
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

      <Section title="টুলস">
        <div className="tool-grid">
          {TOOLS.map(({ href, title, text, Icon }) => (
            <Link key={href} href={href} className="tool-tile">
              <span className="tool-ic">
                <Icon aria-hidden="true" />
              </span>
              <span>
                <b>{title}</b>
                <span>{text}</span>
              </span>
            </Link>
          ))}
        </div>
      </Section>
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
