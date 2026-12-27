import { Suspense } from "react";
import { PageSkeleton } from "@/components/page-skeleton";
import { appDbError } from "@/lib/app-control";
import { requireAdmin } from "@/lib/supabase/require-admin";
import { ExtraPosts, type ExtraRow } from "./extra-posts";

async function Content() {
  const { supabase } = await requireAdmin();
  const [posts, setting] = await Promise.all([
    supabase.from("extra_posts").select("id,kind,fits,text,status,used_at").order("id").limit(500),
    supabase.from("settings").select("value").eq("key", "extra_posts").maybeSingle(),
  ]);
  const error = posts.error ?? setting.error;
  if (error) {
    return (
      <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800 dark:border-red-900 dark:bg-red-950/60 dark:text-red-300">
        {appDbError(error)}
      </p>
    );
  }
  return <ExtraPosts posts={(posts.data ?? []) as ExtraRow[]} on={setting.data?.value !== false} />;
}

export default function ExtraPostsPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-zinc-950 dark:text-zinc-50">
          মোটিভেশন ও টিপস <span className="text-base font-normal text-zinc-500">(Extra posts)</span>
        </h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          ভর্তির মৌসুমে ৩ দিনে একটা, রাত ৯টার পরে। সামনের ৩০ দিনে কোনো পরীক্ষা বা আবেদনের শেষ তারিখ না থাকলে প্রতিদিন একটা, বিকেল ৫টার পরে।
          শুধু অনুমোদিত পোস্ট যায়, আর একটা পোস্ট একবারই যায়।
        </p>
      </div>
      <Suspense fallback={<PageSkeleton />}>
        <Content />
      </Suspense>
    </div>
  );
}
