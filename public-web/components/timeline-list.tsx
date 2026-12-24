import { ExternalLink } from "lucide-react";
import { bnDigits, daysUntil, formatDayBn, STATUS_LABELS, type EventStatus } from "@/lib/dates";
import { eventLabel } from "@/lib/labels";
import type { MonthGroup, TimelineRow } from "@/lib/timeline";
import { PastToggle } from "./past-toggle";
import { SaveButton } from "./save-button";

const CHIP: Record<EventStatus, string> = {
  today: "bg-danger text-surface font-semibold",
  last_day: "bg-danger text-surface font-semibold",
  running: "border border-brand text-brand font-semibold",
  upcoming: "border border-rule text-muted",
  past: "border border-rule text-muted",
};

function prevLabel(previous: NonNullable<TimelineRow["previousDate"]>) {
  return previous.iso
    ? `${formatDayBn(previous.iso).day} ${formatDayBn(previous.iso).month}`
    : previous.text;
}

function PrevDate({ previous }: { previous: NonNullable<TimelineRow["previousDate"]> }) {
  const label = prevLabel(previous);
  return (
    <>
      <span className="sr-only">আগের তারিখ</span>
      <del className="block text-sm text-muted">{label}</del>
    </>
  );
}

export function TimelineRowItem({ row, today, showDays }: { row: TimelineRow; today?: string; showDays?: boolean }) {
  const { event, inst, unit, status, source, previousDate } = row;
  const d = formatDayBn(event.date!);
  const end = event.end_date && event.end_date !== event.date ? formatDayBn(event.end_date) : null;
  const left =
    showDays && today && (status === "running" || status === "last_day" || event.event_type === "application_deadline")
      ? daysUntil(event.end_date ?? event.date!, today)
      : null;
  const meta: React.ReactNode[] = [];
  if (unit) meta.push(unit.name_bn);
  if (end) meta.push(`${end.day} ${end.month} পর্যন্ত`);
  if (event.time_text) meta.push(event.time_text);
  if (left !== null) meta.push(left === 0 ? "আজই শেষ" : `আর ${bnDigits(left)} দিন বাকি`);
  if (previousDate?.field === "end_date") {
    meta.push(`আগে শেষ ছিল ${prevLabel(previousDate)}`);
  }
  if (source?.href) {
    meta.push(
      <a
        key="src"
        href={source.href}
        target="_blank"
        rel="noopener noreferrer"
        className="inline-flex min-h-11 items-center gap-1 text-brand underline underline-offset-2"
      >
        {source.label}
        <ExternalLink size={14} aria-hidden="true" />
      </a>,
    );
  } else if (source) {
    meta.push(source.label);
  }
  return (
    <li data-slug={inst.slug} className="grid grid-cols-[4.5rem_1fr] gap-x-3 border-b border-rule py-4">
      <div className="leading-tight">
        {previousDate?.field === "date" && <PrevDate previous={previousDate} />}
        <div className="font-date text-5xl leading-none">{d.day}</div>
        <div className="mt-1 text-sm text-muted">{d.month}<br />{d.weekday}</div>
      </div>
      <div className="min-w-0">
        <div className="flex items-start justify-between gap-2">
          <p className="min-w-0 font-semibold">
            {inst.short ?? inst.name_bn} · {eventLabel(event.event_type)}
          </p>
          <div className="flex shrink-0 items-center gap-1">
            <span className={`rounded-full px-3 py-0.5 text-sm ${CHIP[status]}`}>
              {STATUS_LABELS[status]}
            </span>
            <SaveButton slug={inst.slug} name={inst.short ?? inst.name_bn} />
          </div>
        </div>
        <p className="text-sm text-muted">
          {meta.map((m, i) => (
            <span key={i}>{i > 0 && " · "}{m}</span>
          ))}
        </p>
      </div>
    </li>
  );
}

function Groups({ groups, today }: { groups: MonthGroup[]; today: string }) {
  return (
    <>
      {groups.map((g) => (
        <section key={g.key} aria-labelledby={`m-${g.key}`}>
          <h2
            id={`m-${g.key}`}
            className="sticky top-0 border-b border-rule bg-paper py-2 text-lg font-semibold"
          >
            {g.label}
          </h2>
          <ul>
            {g.rows.map((r) => (
              <TimelineRowItem key={r.event.id} row={r} today={today} />
            ))}
          </ul>
        </section>
      ))}
    </>
  );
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
    <div>
      {pastCount > 0 && (
        <PastToggle count={pastCount}>
          <Groups groups={past} today={today} />
        </PastToggle>
      )}
      {upcoming.length > 0 ? <Groups groups={upcoming} today={today} /> : emptyUpcoming}
    </div>
  );
}
