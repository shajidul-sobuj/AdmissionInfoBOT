import { CircleAlert, CircleCheck, Info, LoaderCircle, TriangleAlert, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { RUN_STATUS_LABELS, formatTimeAgoBn } from "@/lib/format";
import { currentCycle, lastStartedAt, nextRunAt, type Issue, type StepState, type SystemData } from "@/lib/system-status";

const cardClass = "rounded-2xl border border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900";

const BANNER = {
  ok: { text: "সব ঠিক আছে", Icon: CircleCheck, cls: "border-emerald-200 bg-emerald-50 text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-200" },
  warn: { text: "কিছু সমস্যা আছে", Icon: TriangleAlert, cls: "border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-900 dark:bg-amber-950/50 dark:text-amber-200" },
  error: { text: "জরুরি সমস্যা আছে", Icon: CircleAlert, cls: "border-red-200 bg-red-50 text-red-900 dark:border-red-900 dark:bg-red-950/50 dark:text-red-200" },
};

const LEVELS: Record<Issue["level"], { Icon: LucideIcon; cls: string; label: string }> = {
  error: { Icon: CircleAlert, cls: "text-red-700 dark:text-red-400", label: "জরুরি" },
  warn: { Icon: TriangleAlert, cls: "text-amber-700 dark:text-amber-400", label: "সতর্কতা" },
  info: { Icon: Info, cls: "text-sky-700 dark:text-sky-400", label: "জানার জন্য" },
};

/** One line for the overall state, then what is wrong and where to fix it. */
export function IssuePanel({ issues, limit = issues.length }: { issues: Issue[]; limit?: number }) {
  const { text, Icon, cls } = BANNER[issues.some((i) => i.level === "error") ? "error" : issues.some((i) => i.level === "warn") ? "warn" : "ok"];
  const rest = issues.length - limit;
  return (
    <section aria-label="সমস্যা" className={`overflow-hidden ${cardClass}`}>
      <p role="status" className={`flex items-center gap-2 border-b px-4 py-3 font-semibold ${cls}`}>
        <Icon className="size-5 shrink-0" aria-hidden="true" />
        {text}
      </p>
      {issues.length > 0 && (
        <ul className="divide-y divide-zinc-200 dark:divide-zinc-800">
          {issues.slice(0, limit).map((issue) => {
            const level = LEVELS[issue.level];
            return (
              <li key={issue.key}>
                <Link href={issue.href} className="flex gap-3 px-4 py-3 hover:bg-zinc-50 dark:hover:bg-zinc-800/60">
                  <level.Icon className={`mt-0.5 size-4 shrink-0 ${level.cls}`} aria-label={level.label} />
                  <span className="min-w-0">
                    <span className="block text-sm font-medium text-zinc-950 dark:text-zinc-50">{issue.title}</span>
                    {issue.detail && (
                      <span className="line-clamp-2 text-sm break-words text-zinc-600 dark:text-zinc-400">{issue.detail}</span>
                    )}
                  </span>
                </Link>
              </li>
            );
          })}
          {rest > 0 && (
            <li>
              <Link href="/health" className="block px-4 py-3 text-sm font-medium text-zinc-700 hover:underline dark:text-zinc-300">
                আরও {rest}টি দেখুন
              </Link>
            </li>
          )}
        </ul>
      )}
    </section>
  );
}

const STEP: Record<StepState, { cls: string; label: string }> = {
  running: { cls: "bg-sky-500", label: RUN_STATUS_LABELS.running },
  success: { cls: "bg-emerald-500", label: RUN_STATUS_LABELS.success },
  partial: { cls: "bg-amber-500", label: RUN_STATUS_LABELS.partial },
  failed: { cls: "bg-red-500", label: RUN_STATUS_LABELS.failed },
  skipped: { cls: "bg-zinc-300 dark:bg-zinc-600", label: RUN_STATUS_LABELS.skipped },
  waiting: { cls: "bg-zinc-200 dark:bg-zinc-800", label: "বাকি" },
};

const clock = new Intl.DateTimeFormat("bn-BD", { timeZone: "Asia/Dhaka", hour: "numeric", minute: "2-digit" });

/** What the bot is doing now, agent by agent, and when it should run next. */
export function NowCard({ system, now }: { system: SystemData; now: Date }) {
  const { byAgent, enabled } = system;
  const { steps, running } = currentCycle(byAgent, enabled, now);
  const active = running && steps.find((s) => s.agent.key === running.worker);
  return (
    <section aria-label="এখন কী চলছে" className={`p-4 ${cardClass}`}>
      <div className="flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
        <p className="flex items-center gap-2 font-semibold text-zinc-950 dark:text-zinc-50">
          {running && <LoaderCircle className="size-4 animate-spin text-sky-600 dark:text-sky-400" aria-hidden="true" />}
          {running ? `এখন কাজ করছে: ${active?.agent.nameBn ?? running.worker}` : "বট এখন বিশ্রামে"}
        </p>
        <p className="text-sm text-zinc-600 dark:text-zinc-400">
          {running
            ? `শুরু: ${formatTimeAgoBn(running.started_at, now)}`
            : `শেষ রান: ${formatTimeAgoBn(lastStartedAt(byAgent), now)}। পরের রান: ${clock.format(nextRunAt(now))} (দেরি হতে পারে)`}
        </p>
      </div>
      <ol className="mt-3 grid grid-cols-7 gap-1.5">
        {steps.map(({ agent, state }) => (
          <li key={agent.key} className="min-w-0">
            <Link href={`/agents/${agent.key}`} title={`${agent.nameBn}: ${STEP[state].label}`} className="block py-1">
              <span className={`block h-2 rounded-full ${STEP[state].cls} ${state === "running" ? "animate-pulse" : ""}`} />
              <span className="mt-1 hidden truncate text-xs text-zinc-600 sm:block dark:text-zinc-400">{agent.nameBn}</span>
              <span className="sr-only">{`${agent.nameBn}: ${STEP[state].label}`}</span>
            </Link>
          </li>
        ))}
      </ol>
    </section>
  );
}
