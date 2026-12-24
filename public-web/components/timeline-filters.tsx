"use client";

import { useRouter } from "next/navigation";
import { CATEGORY_LABELS, EVENT_GROUPS } from "@/lib/labels";

type Option = { key: string; label: string };

function Group({
  legend,
  options,
  value,
  onPick,
}: {
  legend: string;
  options: Option[];
  value: string | undefined;
  onPick: (key: string | undefined) => void;
}) {
  const all: Option[] = [{ key: "", label: "সব" }, ...options];
  return (
    <fieldset className="min-w-0">
      <legend className="mb-1 text-sm text-muted">{legend}</legend>
      <div className="flex flex-wrap gap-2">
        {all.map((o) => {
          const active = (value ?? "") === o.key;
          return (
            <button
              key={o.key}
              type="button"
              aria-pressed={active}
              onClick={() => onPick(o.key || undefined)}
              className={`min-h-11 rounded-full border px-4 text-base ${
                active
                  ? "border-brand bg-brand font-semibold text-surface"
                  : "border-rule bg-surface text-ink hover:border-brand"
              }`}
            >
              {o.label}
            </button>
          );
        })}
      </div>
    </fieldset>
  );
}

/** Filters live in the URL (?type=exam&cat=engineering) so links are shareable. */
export function TimelineFilters({
  type,
  cat,
  categories,
}: {
  type: string | undefined;
  cat: string | undefined;
  categories: string[];
}) {
  const router = useRouter();
  function update(next: { type?: string; cat?: string }) {
    const params = new URLSearchParams();
    const t = "type" in next ? next.type : type;
    const c = "cat" in next ? next.cat : cat;
    if (t) params.set("type", t);
    if (c) params.set("cat", c);
    const qs = params.toString();
    router.replace(qs ? `/timeline?${qs}` : "/timeline", { scroll: false });
  }
  return (
    <div className="mb-6 flex flex-col gap-4">
      <Group
        legend="ধরন"
        options={EVENT_GROUPS.map((g) => ({ key: g.key, label: g.label }))}
        value={type}
        onPick={(k) => update({ type: k })}
      />
      {categories.length > 1 && (
        <Group
          legend="ক্যাটাগরি"
          options={categories.map((c) => ({ key: c, label: CATEGORY_LABELS[c] }))}
          value={cat}
          onPick={(k) => update({ cat: k })}
        />
      )}
    </div>
  );
}
