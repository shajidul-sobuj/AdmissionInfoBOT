import { Suspense } from "react";
import { PageSkeleton } from "@/components/page-skeleton";
import { appDbError, type NoticeRow } from "@/lib/app-control";
import { requireAdmin } from "@/lib/supabase/require-admin";
import { NoticeManager } from "./notice-manager";

async function Content() {
  const { supabase } = await requireAdmin();
  const { data, error } = await supabase
    .from("announcements")
    .select("id,kind,place,title,body,link_url,link_label,image_url,repeat,active,starts_at,ends_at,created_at")
    .order("id", { ascending: false })
    .limit(100);
  if (error) {
    return (
      <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800 dark:border-red-900 dark:bg-red-950/60 dark:text-red-300">
        {appDbError(error)}
      </p>
    );
  }
  return <NoticeManager notices={(data ?? []) as NoticeRow[]} now={new Date().toISOString()} />;
}

export default function NoticesPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-zinc-950 dark:text-zinc-50">
          নোটিশ ও বিজ্ঞাপন <span className="text-base font-normal text-zinc-500">(Notices & ads)</span>
        </h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          পাবলিক অ্যাপে পপআপ বা পেজের উপরে দেখানোর জন্য। বদল করলে অ্যাপে আসতে ১-২ মিনিট লাগে।
        </p>
      </div>
      <Suspense fallback={<PageSkeleton />}>
        <Content />
      </Suspense>
    </div>
  );
}
