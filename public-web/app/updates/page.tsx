import type { Metadata } from "next";
import { Suspense } from "react";
import { connection } from "next/server";
import { Ext, Loading, PageHead } from "@/components/bits";
import { Change } from "@/components/change";
import { ChannelLink } from "@/components/app-context";
import { EmptyState, LoadError } from "@/components/empty-state";
import { MarkSeen, NewBadge } from "@/components/new-badge";
import { getSeason, getUpdates } from "@/lib/data";
import { formatDayBn } from "@/lib/dates";
import { postPlainText } from "@/lib/post-text";
import { buildUpdateFeed, type UpdateItem } from "@/lib/updates";

export const metadata: Metadata = {
  title: "Updates",
  description: "চ্যানেলের সর্বশেষ পোস্ট, অফিসিয়াল নোটিশ ও বদলে যাওয়া তারিখ।",
};

const KIND = {
  post: ["Channel post", "pill-brand"],
  notice: ["Official notice", "pill-ok"],
  change: ["Date changed", "pill-warn"],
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
          {item.links.map((l) => (
            <Ext key={l.href} href={l.href}>
              {l.label}
            </Ext>
          ))}
          <ChannelLink className="link link-row" label="View in channel" />
        </>
      )}
      {item.kind === "notice" && <Ext href={item.href}>{item.title}</Ext>}
      {item.kind === "change" && (
        <>
          <p className="notice-title">{item.title}</p>
          <Change from={item.oldText} to={item.newText} />
          {item.href && <Ext href={item.href}>View source</Ext>}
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
      <PageHead title="Updates" sub="চ্যানেলের পোস্ট, নতুন নোটিশ আর যে তারিখ বদলেছে।" />
      <MarkSeen />
      <Suspense fallback={<Loading />}>
        <Feed />
      </Suspense>
    </>
  );
}
