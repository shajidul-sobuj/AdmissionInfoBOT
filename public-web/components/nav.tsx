"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { CalendarDays, GraduationCap, House, ListChecks, Wrench } from "lucide-react";

const ITEMS = [
  { href: "/", label: "হোম", Icon: House },
  { href: "/timeline", label: "টাইমলাইন", Icon: CalendarDays },
  { href: "/universities", label: "ভার্সিটি", Icon: GraduationCap },
  { href: "/plan", label: "আমার প্ল্যান", Icon: ListChecks },
  { href: "/tools", label: "টুলস", Icon: Wrench },
] as const;

function isActive(pathname: string, href: string) {
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`);
}

export function Nav() {
  const pathname = usePathname();
  return (
    <nav
      aria-label="প্রধান মেনু"
      className="fixed inset-x-0 bottom-0 z-10 border-t border-rule bg-surface md:static md:border-t-0 md:border-b"
    >
      <ul className="mx-auto flex max-w-[680px] md:mx-0 md:px-3">
        {ITEMS.map(({ href, label, Icon }) => {
          const active = isActive(pathname, href);
          return (
            <li key={href} className="flex-1 md:flex-none">
              <Link
                href={href}
                aria-current={active ? "page" : undefined}
                className={`flex min-h-14 flex-col items-center justify-center gap-0.5 px-2 text-sm md:min-h-11 md:flex-row md:gap-2 md:px-3 ${
                  active ? "font-semibold text-brand" : "text-muted hover:text-ink"
                }`}
              >
                <Icon size={20} aria-hidden="true" />
                {label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
