import Link from "next/link";
import { Suspense } from "react";
import { Pagination } from "@/components/pagination";
import {
  PAGE_SIZE,
  POST_STATUSES,
  type PostRow,
  type PostStatus,
} from "@/lib/db-types";
import { firstParam, parsePageParam, POST_STATUS_LABELS } from "@/lib/format";
import { requireAdmin } from "@/lib/supabase/require-admin";
import { PostCard } from "./post-card";

type PostsPageProps = {
  searchParams: Promise<{
    status?: string | string[];
    id?: string | string[];
    page?: string | string[];
  }>;
};

async function PostsContent({ searchParams }: PostsPageProps) {
  const { supabase, email } = await requireAdmin();
  const sp = await searchParams;

  const rawStatus = firstParam(sp.status);
  const rawId = firstParam(sp.id);
  const focusId = rawId ? Number.parseInt(rawId, 10) : NaN;
  const hasFocusId = Number.isFinite(focusId) && focusId > 0;

  const activeStatus: PostStatus = POST_STATUSES.includes(
    rawStatus as PostStatus,
  )
    ? (rawStatus as PostStatus)
    : "pending_approval";

  const page = parsePageParam(sp.page);
  const from = (page - 1) * PAGE_SIZE;
  const to = from + PAGE_SIZE - 1;

  const channelUsername =
    process.env.NEXT_PUBLIC_CHANNEL_USERNAME?.trim() || null;

  const [focusRes, listRes, ...tabCountRes] = await Promise.all([
    hasFocusId
      ? supabase
          .from("posts")
          .select("*")
          .eq("id", focusId)
          .maybeSingle()
      : Promise.resolve({ data: null, error: null }),
    supabase
      .from("posts")
      .select("*", { count: "exact" })
      .eq("status", activeStatus)
      .order("created_at", { ascending: false })
      .range(from, to),
    ...POST_STATUSES.map((status) =>
      supabase
        .from("posts")
        .select("*", { count: "exact", head: true })
        .eq("status", status),
    ),
  ]);

  const focusedPost = (focusRes.data as PostRow | null) ?? null;
  const posts = (listRes.data ?? []) as PostRow[];
  const totalCount = listRes.count ?? 0;

  const tabCounts = Object.fromEntries(
    POST_STATUSES.map((status, i) => [status, tabCountRes[i]?.count ?? 0]),
  ) as Record<PostStatus, number>;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-zinc-950 dark:text-zinc-50">
          পোস্ট ব্যবস্থাপনা <span className="text-base font-normal text-zinc-500">(Posts)</span>
        </h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          অনুমোদন করলে পোস্টটি <code className="font-mono text-xs">scheduled</code> হবে এবং
          পরবর্তী পাবলিশার রানে টেলিগ্রাম চ্যানেলে যাবে।
        </p>
      </div>

      {/* Focused post (e.g. from Telegram /posts?id=<id>) */}
      {hasFocusId && (
        <section className="space-y-2">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-amber-800 dark:text-amber-300">
              নির্বাচিত পোস্ট #{focusId}
            </h2>
            <Link
              href={`/posts?status=${activeStatus}`}
              className="text-xs text-zinc-500 underline hover:text-zinc-900 dark:hover:text-zinc-100"
            >
              ফিল্টার সরান
            </Link>
          </div>
          {focusedPost ? (
            <PostCard
              post={focusedPost}
              adminEmail={email}
              channelUsername={channelUsername}
              autoOpenEdit
            />
          ) : (
            <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-900 dark:bg-amber-950/50 dark:text-amber-200">
              পোস্ট #{focusId} পাওয়া যায়নি।
            </div>
          )}
        </section>
      )}

      {/* Status tabs */}
      <div className="flex gap-1.5 overflow-x-auto pb-1" role="tablist">
        {POST_STATUSES.map((status) => {
          const active = status === activeStatus;
          return (
            <Link
              key={status}
              href={`/posts?status=${status}`}
              role="tab"
              aria-selected={active}
              className={`inline-flex shrink-0 items-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-medium transition ${
                active
                  ? "border-zinc-900 bg-zinc-900 text-white dark:border-zinc-100 dark:bg-zinc-100 dark:text-zinc-950"
                  : "border-zinc-200 bg-white text-zinc-700 hover:bg-zinc-100 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300 dark:hover:bg-zinc-800"
              }`}
            >
              <span>{POST_STATUS_LABELS[status]}</span>
              <span
                className={`rounded-full px-1.5 py-0.5 font-mono text-[10px] ${
                  active
                    ? "bg-white/20 text-white dark:bg-black/15 dark:text-zinc-950"
                    : "bg-zinc-100 text-zinc-600 dark:bg-zinc-800 dark:text-zinc-400"
                }`}
              >
                {tabCounts[status]}
              </span>
            </Link>
          );
        })}
      </div>

      {listRes.error && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-900 dark:border-red-900 dark:bg-red-950/60 dark:text-red-200"
        >
          পোস্ট লোড করতে ত্রুটি হয়েছে: {listRes.error.message}
        </div>
      )}

      {posts.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-zinc-300 bg-white p-10 text-center text-sm text-zinc-500 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-400">
          এই ট্যাবে কোনো পোস্ট নেই।
        </div>
      ) : (
        <div className="space-y-4">
          {posts
            .filter((p) => !focusedPost || p.id !== focusedPost.id)
            .map((post) => (
              <PostCard
                key={post.id}
                post={post}
                adminEmail={email}
                channelUsername={channelUsername}
              />
            ))}
        </div>
      )}

      <Pagination
        basePath="/posts"
        page={page}
        totalCount={totalCount}
        params={{ status: activeStatus }}
      />
    </div>
  );
}

export default function PostsPage({ searchParams }: PostsPageProps) {
  return (
    <Suspense
      fallback={
        <div className="space-y-4">
          <div className="h-8 w-52 animate-pulse rounded bg-zinc-200 dark:bg-zinc-800" />
          <div className="h-10 animate-pulse rounded-xl bg-zinc-200/70 dark:bg-zinc-800/70" />
          <div className="h-48 animate-pulse rounded-2xl bg-zinc-200/70 dark:bg-zinc-800/70" />
        </div>
      }
    >
      <PostsContent searchParams={searchParams} />
    </Suspense>
  );
}
