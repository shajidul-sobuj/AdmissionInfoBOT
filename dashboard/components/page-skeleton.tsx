export function PageSkeleton() {
  return (
    <div className="space-y-4" aria-busy="true" aria-label="লোড হচ্ছে">
      <div className="h-8 w-48 animate-pulse rounded bg-zinc-200 dark:bg-zinc-800" />
      <div className="h-24 animate-pulse rounded-2xl bg-zinc-200/70 dark:bg-zinc-800/70" />
      <div className="h-80 animate-pulse rounded-2xl bg-zinc-200/70 dark:bg-zinc-800/70" />
    </div>
  );
}
