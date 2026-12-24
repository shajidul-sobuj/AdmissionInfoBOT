import type { Metadata } from "next";
import { Suspense } from "react";
import { connection } from "next/server";
import { ExternalLink } from "lucide-react";
import { CHANNEL_URL, EmptyState, LoadError } from "@/components/empty-state";
import { getSeason, getUpdates } from "@/lib/data";
import { formatDayBn } from "@/lib/dates";
import { postPlainText } from "@/lib/post-text";
import { buildUpdateFeed, type UpdateItem } from "@/lib/updates";

export const metadata: Metadata = {
  title: "আপডেট · ভর্তি তথ্য লাগবে",
  description: "চ্যানেলের সর্বশেষ পোস্ট, অফিসিয়াল নোটিশ ও বদলে যাওয়া তারিখ।",
};

function Ext({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex min-h-11 items-center gap-1 font-semibold text-brand underline underline-offset-2"
    >
      {children}
      <ExternalLink size={14} aria-hidden="true" />
    </a>
  );
}

function Item({ item }: { item: UpdateItem }) {
  return (
    <li className="border-b border-rule py-3">
      <p className="text-sm text-muted">
        {item.kind === "post" ? "চ্যানেল পোস্ট" : item.kind === "notice" ? "অফিসিয়াল নোটিশ" : "তারিখ বদলেছে"}
        {item.date && ` · ${formatDayBn(item.date).full}`}
      </p>
      {item.kind === "post" && (
        <>
          <p className="mt-1 whitespace-pre-line break-words">{postPlainText(item.text)}</p>
          <Ext href={CHANNEL_URL}>চ্যানেলে দেখুন</Ext>
        </>
      )}
      {item.kind === "notice" && (
        <Ext href={item.href}>{item.title}</Ext>
      )}
      {item.kind === "change" && (
        <>
          <p className="mt-1 font-semibold">{item.title}</p>
          <p className="text-muted">
            <del>{valueText(item.oldText)}</del> → {valueText(item.newText)}
          </p>
          {item.href && <Ext href={item.href}>সূত্র দেখুন</Ext>}
        </>
      )}
    </li>
  );
}

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;
const valueText = (v: string | null) => (v === null ? "—" : ISO_DATE.test(v) ? formatDayBn(v).full : v);

async function Feed() {
  await connection();
  const [updates, season] = await Promise.all([getUpdates(), getSeason()]);
  if (!updates.ok) return <LoadError />;
  const feed = buildUpdateFeed(
    updates.data,
    season.ok ? season.data : { institutions: [], cycles: [], events: [] },
  );
  if (feed.length === 0) {
    return (
      <EmptyState
        title="এখনো কোনো আপডেট নেই"
        body="নতুন নোটিশ বা তারিখের বদল এলে এখানে দেখা যাবে। সবার আগে পেতে চ্যানেলে থাকুন।"
      />
    );
  }
  return (
    <ul>
      {feed.map((item) => (
        <Item key={item.key} item={item} />
      ))}
    </ul>
  );
}

export default function UpdatesPage() {
  return (
    <main>
      <h1 className="mb-4 text-3xl font-bold">আপডেট</h1>
      <Suspense fallback={<p className="text-muted">লোড হচ্ছে…</p>}>
        <Feed />
      </Suspense>
    </main>
  );
}
