import { Suspense } from "react";
import { formatDateTimeBn } from "@/lib/format";
import { requireAdmin } from "@/lib/supabase/require-admin";
import { PauseToggle } from "./pause-toggle";

type ThresholdItem = {
  envKey: string;
  labelBn: string;
  value: string;
  source: "env" | "default";
};

function readThresholds(): ThresholdItem[] {
  const defs: Array<[string, string, string]> = [
    ["POSTS_PER_HOUR", "প্রতি ঘণ্টায় সর্বোচ্চ পোস্ট", "8"],
    ["APPROVAL_REALERT_HOURS", "জরুরি অনুমোদন রি-অ্যালার্ট (ঘণ্টা)", "2"],
    ["APPROVAL_EXPIRE_DAYS", "অপেক্ষমাণ পোস্টের মেয়াদ (দিন)", "7"],
    ["LLM_MAX_CALLS_PER_RUN", "প্রতি রানে সর্বোচ্চ AI কল", "15"],
    ["AUTO_POST_MIN_CONFIDENCE", "অটো-পোস্ট ন্যূনতম কনফিডেন্স", "0.8"],
    ["MAX_ITEMS_PER_SOURCE", "প্রতি সোর্সে সর্বোচ্চ আইটেম", "30"],
    ["DIGEST_HOUR", "ডেইলি ডাইজেস্টের সময় (ঘণ্টা, ঢাকা)", "20"],
    ["SOURCE_FAIL_ALERT_THRESHOLD", "সোর্স ব্যর্থতার অ্যালার্ট সীমা", "3"],
    ["TIMEZONE", "টাইমজোন", "Asia/Dhaka"],
    ["NEXT_PUBLIC_CHANNEL_USERNAME", "টেলিগ্রাম চ্যানেল ইউজারনেম", "সেট করা হয়নি"],
  ];

  return defs.map(([envKey, labelBn, fallback]) => {
    const raw = process.env[envKey]?.trim();
    return {
      envKey,
      labelBn,
      value: raw || fallback,
      source: raw ? "env" : "default",
    };
  });
}

async function SettingsContent() {
  const { supabase } = await requireAdmin();

  const { data: pausedRow } = await supabase
    .from("settings")
    .select("key,value,updated_at")
    .eq("key", "paused")
    .maybeSingle();

  const isPaused = pausedRow?.value === true;
  const thresholds = readThresholds();

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-zinc-950 dark:text-zinc-50">
          সেটিংস <span className="text-base font-normal text-zinc-500">(Settings)</span>
        </h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          অটো-পোস্ট পজ/রিজিউম নিয়ন্ত্রণ এবং বটের কনফিগারেশন সীমা।
        </p>
      </div>

      {/* Pause / Resume control */}
      <section className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-xs dark:border-zinc-800 dark:bg-zinc-900">
        <PauseToggle initialPaused={isPaused} />
        {pausedRow?.updated_at && (
          <p className="mt-3 border-t border-zinc-100 pt-2.5 text-xs text-zinc-500 dark:border-zinc-800">
            সর্বশেষ পরিবর্তন: {formatDateTimeBn(pausedRow.updated_at)}
          </p>
        )}
      </section>

      {/* Read-only thresholds from env */}
      <section className="rounded-2xl border border-zinc-200 bg-white shadow-xs dark:border-zinc-800 dark:bg-zinc-900">
        <div className="border-b border-zinc-200 px-5 py-4 dark:border-zinc-800">
          <h2 className="text-base font-semibold text-zinc-950 dark:text-zinc-50">
            পরিবেশ ভেরিয়েবল সীমা (Read-only Thresholds)
          </h2>
          <p className="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">
            শুধুমাত্র দেখার জন্য (টেক্সট)। পরিবর্তন করতে GitHub Secrets / Vercel Environment
            Variables আপডেট করুন।
          </p>
        </div>

        <dl className="divide-y divide-zinc-200 dark:divide-zinc-800">
          {thresholds.map((item) => (
            <div
              key={item.envKey}
              className="flex flex-col gap-1 px-5 py-3 sm:flex-row sm:items-center sm:justify-between"
            >
              <div>
                <dt className="text-sm font-medium text-zinc-900 dark:text-zinc-100">
                  {item.labelBn}
                </dt>
                <p className="font-mono text-[11px] text-zinc-500">
                  {item.envKey}
                </p>
              </div>
              <dd className="flex items-center gap-2 font-mono text-sm text-zinc-800 dark:text-zinc-200">
                <span>{item.value}</span>
                <span className="rounded bg-zinc-100 px-1.5 py-0.5 text-[10px] text-zinc-500 dark:bg-zinc-800 dark:text-zinc-400">
                  {item.source}
                </span>
              </dd>
            </div>
          ))}
        </dl>
      </section>
    </div>
  );
}

export default function SettingsPage() {
  return (
    <Suspense
      fallback={
        <div className="space-y-4">
          <div className="h-8 w-44 animate-pulse rounded bg-zinc-200 dark:bg-zinc-800" />
          <div className="h-32 animate-pulse rounded-2xl bg-zinc-200/70 dark:bg-zinc-800/70" />
          <div className="h-72 animate-pulse rounded-2xl bg-zinc-200/70 dark:bg-zinc-800/70" />
        </div>
      }
    >
      <SettingsContent />
    </Suspense>
  );
}
