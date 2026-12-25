import Link from "next/link";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { bnDigits, formatDayBn, MONTHS_FULL } from "@/lib/dates";
import { monthGrid, rowsByDay, rowsWithin, shiftMonth } from "@/lib/month";
import type { TimelineRow } from "@/lib/timeline";
import { TimelineRowItem } from "./timeline-list";

const WEEKDAYS = ["শনি", "রবি", "সোম", "মঙ্গল", "বুধ", "বৃহ", "শুক্র"];
/** Marker shape: round for exams, square for application dates, ring for the rest. */
const kind = (r: TimelineRow) =>
  r.event.event_type === "exam" ? "" : /^(application|registration)/.test(r.event.event_type) ? "dl" : "ot";

export function MonthView({
  rows,
  month,
  day,
  today,
  href,
  countable,
}: {
  rows: TimelineRow[];
  month: string;
  day: string | undefined;
  today: string;
  href: (m: string, d?: string) => string;
  /** False while "only saved" hides rows in the browser, where the server cannot count them. */
  countable: boolean;
}) {
  const [y, m] = month.split("-").map(Number);
  const label = `${MONTHS_FULL[m - 1]} ${bnDigits(y)}`;
  const byDay = rowsByDay(rows);
  const grid = monthGrid(month);
  const picked = grid.find((c) => c.inMonth && c.iso === day)?.iso;
  // The grid marks first and last days; the list also has what is running in between.
  const list = picked ? rowsWithin(rows, picked, picked) : rowsWithin(rows, `${month}-01`, `${month}-31`);

  return (
    <>
      <div className="cal-head">
        <Link href={href(shiftMonth(month, -1))} scroll={false} className="icon-btn" aria-label="Previous month">
          <ChevronLeft aria-hidden="true" />
        </Link>
        <h2>{label}</h2>
        <Link href={href(shiftMonth(month, 1))} scroll={false} className="icon-btn" aria-label="Next month">
          <ChevronRight aria-hidden="true" />
        </Link>
      </div>
      <div className="cal-grid">
        {WEEKDAYS.map((w) => (
          <div key={w} className="cal-wd" aria-hidden="true">
            {w}
          </div>
        ))}
        {grid.map(({ iso, inMonth }) => {
          const running = rowsWithin(rows, iso, iso).length;
          const own = inMonth ? (byDay.get(iso) ?? []) : [];
          const d = formatDayBn(iso);
          if (!inMonth) {
            return (
              <div key={iso} className="cal-day out" aria-hidden="true">
                <span className="cal-num">{d.day}</span>
              </div>
            );
          }
          return (
            <Link
              key={iso}
              href={href(month, iso)}
              scroll={false}
              aria-label={`${d.weekday}, ${d.full}${countable ? `, ${running ? `${bnDigits(running)}টি তারিখ` : "কিছু নেই"}` : ""}`}
              aria-current={iso === today ? "date" : undefined}
              className={`cal-day ${iso === today ? "today" : ""} ${iso === picked ? "sel" : ""}`}
            >
              <span className="cal-num">{d.day}</span>
              <span className="cal-dots">
                {own.map((r) => (
                  <i key={r.event.id} data-slug={r.inst.slug} className={kind(r)} />
                ))}
              </span>
              {own.slice(0, countable ? 2 : undefined).map((r) => (
                <span key={r.event.id} data-slug={r.inst.slug} className={`cal-ev ${kind(r)}`}>
                  <i className={kind(r)} aria-hidden="true" />
                  {r.inst.short ?? r.inst.name_bn}
                </span>
              ))}
              {countable && own.length > 2 && <span className="cal-more">আরও {bnDigits(own.length - 2)}টি</span>}
            </Link>
          );
        })}
      </div>
      <div className="legend">
        <span>
          <i /> Exam
        </span>
        <span>
          <i className="dl" /> Application
        </span>
        <span>
          <i className="ot" /> Admit card, result, other
        </span>
      </div>

      <div className="section">
        <h2 className="mb-3 text-lg font-semibold">{picked ? `${formatDayBn(picked).weekday}, ${formatDayBn(picked).full}` : `${label}-এর সব তারিখ`}</h2>
        {list.length ? (
          <>
            <ul className="tickets">
              {list.map((r) => (
                <TimelineRowItem key={r.event.id} row={r} today={today} />
              ))}
            </ul>
            {!countable && <p className="empty saved-none">সেভ করা ভার্সিটির কিছু এখানে নেই।</p>}
          </>
        ) : (
          <p className="empty">{picked ? "এই দিনে কিছু নেই।" : "এই মাসে কোনো তারিখ নেই।"}</p>
        )}
      </div>
    </>
  );
}
