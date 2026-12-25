"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Bell, CalendarDays, CircleUserRound, GraduationCap, House } from "lucide-react";

const ITEMS = [
  { href: "/", label: "হোম", Icon: House },
  { href: "/universities", label: "ভার্সিটি", Icon: GraduationCap },
  { href: "/timeline", label: "ক্যালেন্ডার", Icon: CalendarDays },
  { href: "/updates", label: "আপডেট", Icon: Bell },
  { href: "/plan", label: "আমার", Icon: CircleUserRound },
] as const;

function isActive(pathname: string, href: string) {
  if (href === "/universities" && pathname.startsWith("/u/")) return true;
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`);
}

export function NavLinks({ variant, pathname = "" }: { variant: "side" | "dock"; pathname?: string }) {
  return ITEMS.map(({ href, label, Icon }) => {
    const active = isActive(pathname, href);
    return (
      <Link
        key={href}
        href={href}
        aria-current={active ? "page" : undefined}
        className={`${variant === "side" ? "side-link" : "dock-btn"} ${active ? "active" : ""}`}
      >
        <Icon aria-hidden="true" />
        {label}
      </Link>
    );
  });
}

export function ActiveNavLinks({ variant }: { variant: "side" | "dock" }) {
  return <NavLinks variant={variant} pathname={usePathname()} />;
}
