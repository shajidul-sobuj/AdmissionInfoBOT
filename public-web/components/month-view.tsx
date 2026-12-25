import Link from "next/link";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { bnDigits, formatDayBn, MONTHS_FULL } from "@/lib/dates";
import { monthGrid, rowsByDay, shiftMonth } from "@/lib/month";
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
  const list = picked
    ? (byDay.get(picked) ?? [])
    : [...new Set(grid.filter((c) => c.inMonth).flatMap((c) => byDay.get(c.iso) ?? []))];

  return (
    <>
      <div className="cal-head">
        <Link href={href(shiftMonth(month, -1))} scroll={false} className="icon-btn" aria-label="আগের মাস">
          <ChevronLeft aria-hidden="true" />
        </Link>
        <h2>{label}</h2>
        <Link href={href(shiftMonth(month, 1))} scroll={false} className="icon-btn" aria-label="পরের মাস">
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
              aria-label={`${d.weekday}, ${d.full}${countable ? `, ${own.length ? `${bnDigits(own.length)}টি তারিখ` : "কিছু নেই"}` : ""}`}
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
          <i /> পরীক্ষা
        </span>
        <span>
          <i className="dl" /> আবেদন
        </span>
        <span>
          <i className="ot" /> প্রবেশপত্র, ফল ও অন্যান্য
        </span>
      </div>

      <div className="section">
        <h2 className="mb-3 text-lg font-semibold">{picked ? `${formatDayBn(picked).weekday}, ${formatDayBn(picked).full}` : `${label}-এর সব তারিখ`}</h2>
        {list.length ? (
          <ul className="tickets">
            {list.map((r) => (
              <TimelineRowItem key={r.event.id} row={r} today={today} />
            ))}
          </ul>
        ) : (
          <p className="empty">{picked ? "এই দিনে কিছু নেই।" : "এই মাসে কোনো তারিখ নেই।"}</p>
        )}
      </div>
    </>
  );
}
