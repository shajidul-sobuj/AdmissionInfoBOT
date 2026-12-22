import { Suspense, type ReactNode } from "react";
import { DashboardShell } from "@/components/dashboard-shell";
import { requireAdmin } from "@/lib/supabase/require-admin";

async function AuthenticatedLayout({ children }: { children: ReactNode }) {
  const { email } = await requireAdmin();
  return <DashboardShell email={email}>{children}</DashboardShell>;
}

export default function DashboardLayout({
  children,
}: {
  children: ReactNode;
}) {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-zinc-50 text-sm text-zinc-500 dark:bg-zinc-950 dark:text-zinc-400">
          লোড হচ্ছে...
        </div>
      }
    >
      <AuthenticatedLayout>{children}</AuthenticatedLayout>
    </Suspense>
  );
}
