"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Bell, CalendarDays, CircleUserRound, GraduationCap, House } from "lucide-react";

const ITEMS = [
  { href: "/", label: "Home", Icon: House },
  { href: "/universities", label: "Varsity", Icon: GraduationCap },
  { href: "/timeline", label: "Calendar", Icon: CalendarDays },
  { href: "/updates", label: "Updates", Icon: Bell },
  { href: "/plan", label: "Profile", Icon: CircleUserRound },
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
  const pathname = usePathname();
  const at = ITEMS.findIndex((i) => isActive(pathname, i.href));
  return (
    <>
      <NavLinks variant={variant} pathname={pathname} />
      {/* Slides to the open page's item. */}
      <span aria-hidden="true" className={`nav-mark ${at < 0 ? "off" : ""}`} style={{ "--i": Math.max(at, 0) } as React.CSSProperties} />
    </>
  );
}
