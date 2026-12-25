import Link from "next/link";
import { bnDigits, daysUntil, formatDayBn, formatTimeBn, STATUS_LABELS, type EventStatus } from "@/lib/dates";
import { isBucket } from "@/lib/catalog";
import { eventLabel } from "@/lib/labels";
import { logoFor } from "@/lib/logos";
import type { MonthGroup, TimelineRow } from "@/lib/timeline";
import { Ext, Logo, Stub } from "./bits";
import { SaveButton } from "./save-button";

const PILL: Record<EventStatus, string> = {
  today: "pill-bad",
  last_day: "pill-bad",
  running: "pill-brand",
  upcoming: "pill-muted",
  past: "pill-muted",
};

const shortDay = (iso: string) => `${formatDayBn(iso).day} ${formatDayBn(iso).month}`;

/** One date as a ticket. `own`: on the university's own page, so its name, logo and star are left out. */
export function TimelineRowItem({ row, today, own }: { row: TimelineRow; today: string; own?: boolean }) {
  const { event, inst, unit, status, source, previousDate } = row;
  const name = inst.short ?? inst.name_bn;
  const end = event.end_date && event.end_date !== event.date ? event.end_date : null;
  const left = daysUntil(end && event.date! <= today ? end : event.date!, today);
  const before = previousDate && (previousDate.iso ? shortDay(previousDate.iso) : previousDate.text);
  return (
    <li data-slug={inst.slug} className={`ticket ${status === "past" ? "past" : ""}`}>
      <Stub iso={event.date!}>
        {previousDate?.field === "date" && (
          <>
            <span className="sr-only">আগের তারিখ</span>
            <s className="small muted">{before}</s>
          </>
        )}
      </Stub>
      <div className="ticket-body">
        <div className="ticket-top">
          {!own && <Logo src={logoFor(inst)} name={name} size="sm" />}
          <div className="min-w-0 flex-1">
            {own ? (
              <p className="ticket-name">{eventLabel(event.event_type)}</p>
            ) : (
              <>
                {isBucket(inst.slug) ? (
                  <p className="ticket-name">{name}</p>
                ) : (
                  <Link href={`/u/${inst.slug}`} className="ticket-name hover:underline">
                    {name}
                  </Link>
                )}
                <p>{eventLabel(event.event_type)}</p>
              </>
            )}
          </div>
          {!own && !isBucket(inst.slug) && <SaveButton slug={inst.slug} name={name} />}
        </div>
        <div className="ticket-meta">
          {unit && <span>{unit.name_bn}</span>}
          {end && <span>{shortDay(end)} পর্যন্ত</span>}
          {event.time_text && <span>{formatTimeBn(event.time_text)}</span>}
          {previousDate?.field === "end_date" && <span>আগে শেষ ছিল {before}</span>}
        </div>
        <div className="ticket-meta">
          <span className={`pill plain ${PILL[status]}`}>
            {status === "upcoming" ? `${bnDigits(left)} দিন পরে` : STATUS_LABELS[status]}
          </span>
          {status === "running" && <span>আর {bnDigits(left)} দিন</span>}
          {source?.href ? <Ext href={source.href}>{source.label}</Ext> : source && <span>{source.label}</span>}
        </div>
      </div>
    </li>
  );
}

function Groups({ groups, today }: { groups: MonthGroup[]; today: string }) {
  return groups.map((g) => (
    <section key={g.key} aria-labelledby={`m-${g.key}`} className="section">
      <h2 id={`m-${g.key}`} className="mb-3 text-lg font-semibold">
        {g.label}
      </h2>
      <ul className="tickets">
        {g.rows.map((r) => (
          <TimelineRowItem key={r.event.id} row={r} today={today} />
        ))}
      </ul>
    </section>
  ));
}

export function TimelineList({
  past,
  upcoming,
  today,
  emptyUpcoming,
}: {
  past: MonthGroup[];
  upcoming: MonthGroup[];
  today: string;
  emptyUpcoming: React.ReactNode;
}) {
  const pastCount = past.reduce((n, g) => n + g.rows.length, 0);
  return (
    <>
      {pastCount > 0 && (
        <details className="fold card">
          <summary>
            Show past dates<span data-count> ({bnDigits(pastCount)})</span>
          </summary>
          <div className="px-3 pb-3">
            <Groups groups={past} today={today} />
          </div>
        </details>
      )}
      {upcoming.length > 0 ? <Groups groups={upcoming} today={today} /> : emptyUpcoming}
    </>
  );
}
