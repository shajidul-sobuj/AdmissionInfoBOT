"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";
import { LiveBadge, NewItemsButton, useLiveRefresh } from "@/components/live-refresh";
import {
  Activity,
  Bot,
  Building2,
  Ellipsis,
  FileQuestion,
  FileText,
  GitCompare,
  HeartPulse,
  LayoutDashboard,
  Lightbulb,
  Megaphone,
  Radio,
  Send,
  Settings,
  Smartphone,
  type LucideIcon,
} from "lucide-react";

type NavItem = {
  href: string;
  labelBn: string;
  labelEn: string;
  shortBn: string;
  icon: LucideIcon;
};

const NAV_ITEMS: NavItem[] = [
  { href: "/", labelBn: "ওভারভিউ", labelEn: "Overview", shortBn: "ওভারভিউ", icon: LayoutDashboard },
  { href: "/agents", labelBn: "এজেন্ট", labelEn: "Agents", shortBn: "এজেন্ট", icon: Bot },
  { href: "/posts", labelBn: "পোস্ট", labelEn: "Posts", shortBn: "পোস্ট", icon: Send },
  { href: "/activity", labelBn: "কার্যকলাপ", labelEn: "Activity", shortBn: "কার্যকলাপ", icon: Activity },
  { href: "/health", labelBn: "লাইভ স্ট্যাটাস", labelEn: "Live status", shortBn: "স্ট্যাটাস", icon: HeartPulse },
  { href: "/changes", labelBn: "পরিবর্তন", labelEn: "Changes", shortBn: "পরিবর্তন", icon: GitCompare },
  { href: "/documents", labelBn: "ডকুমেন্ট", labelEn: "Documents", shortBn: "ডকুমেন্ট", icon: FileText },
  { href: "/left-out", labelBn: "বাদ দেওয়া নোটিশ", labelEn: "Left out", shortBn: "বাদ", icon: FileQuestion },
  { href: "/institutions", labelBn: "প্রতিষ্ঠান ও সেশন", labelEn: "Institutions", shortBn: "প্রতিষ্ঠান", icon: Building2 },
  { href: "/extra-posts", labelBn: "মোটিভেশন ও টিপস", labelEn: "Extra posts", shortBn: "টিপস", icon: Lightbulb },
  { href: "/notices", labelBn: "নোটিশ ও বিজ্ঞাপন", labelEn: "Notices", shortBn: "নোটিশ", icon: Megaphone },
  { href: "/public-app", labelBn: "পাবলিক অ্যাপ", labelEn: "Public app", shortBn: "অ্যাপ", icon: Smartphone },
  { href: "/sources", labelBn: "সোর্স", labelEn: "Sources", shortBn: "সোর্স", icon: Radio },
  { href: "/settings", labelBn: "সেটিংস", labelEn: "Settings", shortBn: "সেটিংস", icon: Settings },
];

const MOBILE_PRIMARY = NAV_ITEMS.slice(0, 4);
const MOBILE_SECONDARY = NAV_ITEMS.slice(4);

function isActivePath(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
}

export function DashboardShell({
  email,
  children,
}: {
  email: string;
  children: ReactNode;
}) {
  const pathname = usePathname();
  const [moreOpen, setMoreOpen] = useState(false);
  const live = useLiveRefresh();

  const secondaryActive = MOBILE_SECONDARY.some((item) =>
    isActivePath(pathname, item.href),
  );

  return (
    <div className="flex min-h-screen bg-zinc-50 text-zinc-950 dark:bg-zinc-950 dark:text-zinc-50">
      {/* Desktop sidebar */}
      <aside className="hidden lg:flex lg:w-64 lg:shrink-0 lg:flex-col lg:border-r lg:border-zinc-200 lg:bg-white dark:lg:border-zinc-800 dark:lg:bg-zinc-900">
        <div className="border-b border-zinc-200 px-5 py-4 dark:border-zinc-800">
          <p className="text-[11px] font-semibold tracking-wider text-zinc-500 uppercase dark:text-zinc-400">
            Admission Bot
          </p>
          <p className="mt-0.5 text-base font-semibold text-zinc-950 dark:text-zinc-50">
            ভর্তি সংবাদ অ্যাডমিন
          </p>
          <LiveBadge state={live.state} updating={live.updating} />
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4" aria-label="প্রধান নেভিগেশন">
          {NAV_ITEMS.map((item) => {
            const active = isActivePath(pathname, item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center justify-between rounded-xl px-3 py-2 text-sm font-medium transition ${
                  active
                    ? "bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-950"
                    : "text-zinc-700 hover:bg-zinc-100 dark:text-zinc-300 dark:hover:bg-zinc-800/80"
                }`}
              >
                <span className="flex items-center gap-2.5">
                  <item.icon className="size-4 shrink-0" aria-hidden="true" />
                  <span>{item.labelBn}</span>
                </span>
                <span
                  className={`text-[11px] ${
                    active
                      ? "text-zinc-300 dark:text-zinc-600"
                      : "text-zinc-400 dark:text-zinc-500"
                  }`}
                >
                  {item.labelEn}
                </span>
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-zinc-200 p-4 dark:border-zinc-800">
          <p
            className="truncate font-mono text-xs text-zinc-600 dark:text-zinc-400"
            title={email}
          >
            {email}
          </p>
          <form action="/auth/signout" method="post" className="mt-2.5">
            <button
              type="submit"
              className="w-full rounded-lg border border-zinc-300 bg-white px-3 py-1.5 text-xs font-medium text-zinc-800 transition hover:bg-zinc-100 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:bg-zinc-800"
            >
              লগআউট (Sign out)
            </button>
          </form>
        </div>
      </aside>

      {/* Main area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Mobile top header */}
        <header className="sticky top-0 z-20 flex items-center justify-between border-b border-zinc-200 bg-white/95 px-4 py-3 backdrop-blur lg:hidden dark:border-zinc-800 dark:bg-zinc-900/95">
          <div>
            <p className="text-sm font-semibold text-zinc-950 dark:text-zinc-50">
              ভর্তি সংবাদ অ্যাডমিন
            </p>
            <p className="max-w-[200px] truncate font-mono text-[11px] text-zinc-500 dark:text-zinc-400">
              {email}
            </p>
            <LiveBadge state={live.state} updating={live.updating} />
          </div>
          <form action="/auth/signout" method="post">
            <button
              type="submit"
              className="rounded-lg border border-zinc-300 px-2.5 py-1 text-xs font-medium text-zinc-700 hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-200 dark:hover:bg-zinc-800"
            >
              লগআউট
            </button>
          </form>
        </header>

        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 pb-24 sm:px-6 lg:px-8 lg:py-8 lg:pb-10">
          {children}
        </main>
      </div>

      <NewItemsButton hasNew={live.hasNew} refresh={live.refresh} />

      {/* Mobile "More" drawer */}
      {moreOpen && (
        <div
          className="fixed inset-0 z-30 flex items-end bg-black/40 lg:hidden"
          onClick={() => setMoreOpen(false)}
        >
          <div
            className="w-full rounded-t-2xl border-t border-zinc-200 bg-white p-4 pb-20 shadow-xl dark:border-zinc-800 dark:bg-zinc-900"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-3 flex items-center justify-between">
              <p className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">
                আরও পেজ (More)
              </p>
              <button
                type="button"
                onClick={() => setMoreOpen(false)}
                className="rounded-lg px-2 py-1 text-xs text-zinc-500 hover:bg-zinc-100 dark:hover:bg-zinc-800"
              >
                বন্ধ করুন
              </button>
            </div>
            <div className="grid grid-cols-2 gap-2">
              {MOBILE_SECONDARY.map((item) => {
                const active = isActivePath(pathname, item.href);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={() => setMoreOpen(false)}
                    className={`flex items-center gap-2 rounded-xl border px-3 py-2.5 text-sm font-medium ${
                      active
                        ? "border-zinc-900 bg-zinc-900 text-white dark:border-zinc-100 dark:bg-zinc-100 dark:text-zinc-950"
                        : "border-zinc-200 bg-zinc-50 text-zinc-800 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-200"
                    }`}
                  >
                    <item.icon className="size-4 shrink-0" aria-hidden="true" />
                    <span>{item.labelBn}</span>
                  </Link>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {/* Mobile bottom navigation */}
      <nav
        aria-label="মোবাইল নেভিগেশন"
        className="fixed inset-x-0 bottom-0 z-40 grid grid-cols-5 border-t border-zinc-200 bg-white/95 backdrop-blur lg:hidden dark:border-zinc-800 dark:bg-zinc-900/95"
      >
        {MOBILE_PRIMARY.map((item) => {
          const active = isActivePath(pathname, item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={() => setMoreOpen(false)}
              className={`flex flex-col items-center justify-center gap-0.5 py-2 text-[11px] font-medium ${
                active
                  ? "text-zinc-950 dark:text-white"
                  : "text-zinc-500 dark:text-zinc-400"
              }`}
            >
              <item.icon className="size-5" aria-hidden="true" />
              <span className="truncate">{item.shortBn}</span>
            </Link>
          );
        })}

        <button
          type="button"
          onClick={() => setMoreOpen((prev) => !prev)}
          className={`flex flex-col items-center justify-center gap-0.5 py-2 text-[11px] font-medium ${
            moreOpen || secondaryActive
              ? "text-zinc-950 dark:text-white"
              : "text-zinc-500 dark:text-zinc-400"
          }`}
        >
          <Ellipsis className="size-5" aria-hidden="true" />
          <span>আরও</span>
        </button>
      </nav>
    </div>
  );
}
