import Link from "next/link";
import { CATEGORY_LABELS, EVENT_GROUPS } from "@/lib/labels";

export type TimelineQuery = { view?: "month"; m?: string; d?: string; type?: string; cat?: string; saved?: "1" };

/** Everything the calendar shows is in the URL, so views can be shared and work without JavaScript. */
export function timelineHref(q: TimelineQuery): string {
  const params = new URLSearchParams(Object.entries(q).filter((e): e is [string, string] => !!e[1]));
  return params.size ? `/timeline?${params}` : "/timeline";
}

function Chips({ label, items }: { label: string; items: { key: string; text: string; on: boolean; href: string }[] }) {
  return (
    <nav aria-label={label} className="chips">
      {items.map((i) => (
        <Link
          key={i.key}
          href={i.href}
          scroll={false}
          aria-current={i.on ? "true" : undefined}
          className={`chip ${i.on ? "active" : ""}`}
        >
          {i.text}
        </Link>
      ))}
    </nav>
  );
}

export function TimelineFilters({ q, categories }: { q: TimelineQuery; categories: string[] }) {
  const pick = (key: "type" | "cat", options: { key: string; label: string }[], all: string) => [
    { key: "", text: all, on: !q[key], href: timelineHref({ ...q, [key]: undefined }) },
    ...options.map((o) => ({
      key: o.key,
      text: o.label,
      on: q[key] === o.key,
      href: timelineHref({ ...q, [key]: o.key }),
    })),
  ];
  return (
    <div className="stack no-print mb-4">
      <div className="flex flex-wrap items-center gap-2">
        <nav aria-label="কীভাবে দেখাবে" className="seg">
          <Link
            href={timelineHref({ ...q, view: undefined, m: undefined, d: undefined })}
            aria-current={q.view ? undefined : "true"}
            className={q.view ? "" : "active"}
          >
            তালিকা
          </Link>
          <Link href={timelineHref({ ...q, view: "month" })} aria-current={q.view ? "true" : undefined} className={q.view ? "active" : ""}>
            মাস
          </Link>
        </nav>
        <Link
          href={timelineHref({ ...q, saved: q.saved ? undefined : "1" })}
          scroll={false}
          aria-current={q.saved ? "true" : undefined}
          className={`chip ${q.saved ? "active" : ""}`}
        >
          শুধু সেভ করা
        </Link>
      </div>
      <Chips label="কীসের তারিখ" items={pick("type", [...EVENT_GROUPS], "সব তারিখ")} />
      {categories.length > 1 && (
        <Chips label="ভার্সিটির ধরন" items={pick("cat", categories.map((c) => ({ key: c, label: CATEGORY_LABELS[c] })), "সব ধরন")} />
      )}
    </div>
  );
}
