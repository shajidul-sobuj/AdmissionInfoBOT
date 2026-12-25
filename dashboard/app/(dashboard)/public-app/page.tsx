import { Suspense } from "react";
import { PageSkeleton } from "@/components/page-skeleton";
import { appDbError, configToForm } from "@/lib/app-control";
import { requireAdmin } from "@/lib/supabase/require-admin";
import { AppForm } from "./app-form";

async function Content() {
  const { supabase } = await requireAdmin();
  const [row, live] = await Promise.all([
    supabase.from("settings").select("value,updated_at").eq("key", "public_app").maybeSingle(),
    // What the public app reads; missing until migration 0007 has run.
    supabase.rpc("public_app_config"),
  ]);
  const error = row.error ?? live.error;
  // Saving over settings that could not be read would wipe them, so no form then.
  if (error) {
    return (
      <p role="alert" className="text-sm text-red-700 dark:text-red-400">
        {appDbError(error)}
      </p>
    );
  }
  return <AppForm initial={configToForm(row.data?.value)} savedAt={row.data?.updated_at ?? null} />;
}

export default function PublicAppPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-zinc-950 dark:text-zinc-50">
          পাবলিক অ্যাপ <span className="text-base font-normal text-zinc-500">(Public app)</span>
        </h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          শিক্ষার্থীরা যে অ্যাপ দেখে, সেটা এখান থেকে চালান। বদল করলে অ্যাপে আসতে ১-২ মিনিট লাগে।
        </p>
      </div>
      <Suspense fallback={<PageSkeleton />}>
        <Content />
      </Suspense>
    </div>
  );
}
