import type { Metadata } from "next";
import { Suspense } from "react";
import { connection } from "next/server";
import { Ext, Loading, PageHead } from "@/components/bits";
import { Change } from "@/components/change";
import { CHANNEL_URL, EmptyState, LoadError } from "@/components/empty-state";
import { MarkSeen, NewBadge } from "@/components/new-badge";
import { getSeason, getUpdates } from "@/lib/data";
import { formatDayBn } from "@/lib/dates";
import { postPlainText } from "@/lib/post-text";
import { buildUpdateFeed, type UpdateItem } from "@/lib/updates";

export const metadata: Metadata = {
  title: "আপডেট",
  description: "চ্যানেলের সর্বশেষ পোস্ট, অফিসিয়াল নোটিশ ও বদলে যাওয়া তারিখ।",
};

const KIND = {
  post: ["চ্যানেল পোস্ট", "pill-brand"],
  notice: ["অফিসিয়াল নোটিশ", "pill-ok"],
  change: ["তারিখ বদলেছে", "pill-warn"],
} as const;

function Item({ item }: { item: UpdateItem }) {
  const [label, tone] = KIND[item.kind];
  return (
    <li className="card card-pad">
      <div className="notice-meta">
        <span className={`pill plain ${tone}`}>{label}</span>
        {item.date && <span>{formatDayBn(item.date).full}</span>}
        <NewBadge ts={item.ts} />
      </div>
      {item.kind === "post" && (
        <>
          <p className="max-w-prose whitespace-pre-line break-words">{postPlainText(item.text)}</p>
          <Ext href={CHANNEL_URL}>চ্যানেলে দেখো</Ext>
        </>
      )}
      {item.kind === "notice" && <Ext href={item.href}>{item.title}</Ext>}
      {item.kind === "change" && (
        <>
          <p className="notice-title">{item.title}</p>
          <Change from={item.oldText} to={item.newText} />
          {item.href && <Ext href={item.href}>সূত্র দেখো</Ext>}
        </>
      )}
    </li>
  );
}

async function Feed() {
  await connection();
  const [updates, season] = await Promise.all([getUpdates(), getSeason()]);
  if (!updates.ok) return <LoadError />;
  const feed = buildUpdateFeed(updates.data, season.ok ? season.data : { institutions: [], cycles: [], events: [] });
  if (feed.length === 0) {
    return <EmptyState title="এখনো কোনো আপডেট নেই" body="নতুন নোটিশ বা তারিখের বদল এলে এখানে দেখাবে।" />;
  }
  return (
    <ul className="stack">
      {feed.map((item) => (
        <Item key={item.key} item={item} />
      ))}
    </ul>
  );
}

export default function UpdatesPage() {
  return (
    <>
      <PageHead title="আপডেট" sub="চ্যানেলের পোস্ট, নতুন নোটিশ আর যে তারিখ বদলেছে।" />
      <MarkSeen />
      <Suspense fallback={<Loading />}>
        <Feed />
      </Suspense>
    </>
  );
}
