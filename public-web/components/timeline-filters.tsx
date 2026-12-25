import Link from "next/link";
import { CalendarDays, Check, List, Star, X } from "lucide-react";
import { CATEGORY_LABELS, EVENT_GROUPS } from "@/lib/labels";
import { DropMenu } from "./drop-menu";

export type TimelineQuery = { view?: "month"; m?: string; d?: string; type?: string; cat?: string; saved?: "1" };

/** Everything the calendar shows is in the URL, so views can be shared and work without JavaScript. */
export function timelineHref(q: TimelineQuery): string {
  const params = new URLSearchParams(Object.entries(q).filter((e): e is [string, string] => !!e[1]));
  return params.size ? `/timeline?${params}` : "/timeline";
}

export function TimelineFilters({ q, categories }: { q: TimelineQuery; categories: string[] }) {
  const current = (on: boolean) => (on ? "true" : undefined);
  const types = [{ key: undefined, label: "সব" }, ...EVENT_GROUPS];
  const cats = [{ key: undefined, label: "সব ধরনের ভার্সিটি" }, ...categories.map((c) => ({ key: c, label: CATEGORY_LABELS[c] }))];
  return (
    <div className="card filters no-print mb-4">
      <nav aria-label="কীসের তারিখ" className="tabs">
        {types.map((t) => (
          <Link key={t.label} href={timelineHref({ ...q, type: t.key })} scroll={false} aria-current={current(q.type === t.key)}>
            {t.label}
          </Link>
        ))}
      </nav>
      <div className="filters-row">
        {categories.length > 1 && (
          <DropMenu label="ভার্সিটির ধরন" value={q.cat ? CATEGORY_LABELS[q.cat] : "সব ধরন"} on={!!q.cat}>
            {cats.map((c) => (
              <Link key={c.label} href={timelineHref({ ...q, cat: c.key })} scroll={false} aria-current={current(q.cat === c.key)}>
                {c.label}
                {q.cat === c.key && <Check size={16} aria-hidden="true" />}
              </Link>
            ))}
          </DropMenu>
        )}
        <Link
          href={timelineHref({ ...q, saved: q.saved ? undefined : "1" })}
          scroll={false}
          aria-current={current(!!q.saved)}
          className={`chip ${q.saved ? "active" : ""}`}
        >
          <Star size={16} aria-hidden="true" fill={q.saved ? "currentColor" : "none"} />
          সেভ করা
        </Link>
        {(q.type || q.cat || q.saved) && (
          <Link href={timelineHref({ view: q.view, m: q.m })} scroll={false} className="link link-row">
            <X size={16} aria-hidden="true" />
            ফিল্টার মুছো
          </Link>
        )}
        <nav aria-label="কীভাবে দেখাবে" className="seg">
          <Link href={timelineHref({ ...q, view: undefined, m: undefined, d: undefined })} aria-current={current(!q.view)} className={q.view ? "" : "active"}>
            <List size={18} aria-hidden="true" />
            <span className="seg-text">তালিকা</span>
          </Link>
          <Link href={timelineHref({ ...q, view: "month" })} aria-current={current(!!q.view)} className={q.view ? "active" : ""}>
            <CalendarDays size={18} aria-hidden="true" />
            <span className="seg-text">মাস</span>
          </Link>
        </nav>
      </div>
    </div>
  );
}
