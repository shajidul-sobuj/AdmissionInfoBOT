import type { Metadata, Viewport } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { Noto_Sans_Bengali, Hind_Siliguri } from "next/font/google";
import { AppProvider, ChannelLink, IfOn } from "@/components/app-context";
import { ActiveNavLinks, NavLinks } from "@/components/nav";
import { PopupNotice, SiteBody } from "@/components/notices";
import { SearchDialog } from "@/components/search-dialog";
import { SwRegister } from "@/components/sw-register";
import { Toaster } from "@/components/toaster";
import { ThemeToggle } from "@/components/theme-toggle";
import { getApp, getSeason } from "@/lib/data";
import { logoFor } from "@/lib/logos";
import { siteUrl } from "@/lib/site";
import { isBucket } from "@/lib/catalog";
import { noScriptCss, themeScript } from "@/lib/theme";
import "./globals.css";

const head = Noto_Sans_Bengali({
  variable: "--font-head",
  subsets: ["bengali", "latin"],
  weight: ["600", "700"],
  display: "swap",
});

const hind = Hind_Siliguri({
  variable: "--font-hind",
  subsets: ["bengali", "latin"],
  weight: ["400", "500", "600"],
  display: "swap",
});

export const metadata: Metadata = {
  metadataBase: new URL(siteUrl()),
  title: { default: "Admission Info Lagbe?", template: "%s | Admission Info Lagbe?" },
  description:
    "জিপিএ দিয়ে দেখো কোন কোন বিশ্ববিদ্যালয়ে আবেদন করতে পারবে। ভর্তির যাচাই করা তারিখ, ফি আর নিয়ম এক জায়গায়।",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f6f4ee" },
    { media: "(prefers-color-scheme: dark)", color: "#0b1322" },
  ],
};

function Brand() {
  return (
    <Link href="/" className="brand">
      <span className="brand-mark">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src="/brand/logo.jpg" alt="" width={44} height={44} />
      </span>
      <span className="brand-name">
        Admission Info Lagbe?
      </span>
    </Link>
  );
}

async function Search() {
  const season = await getSeason();
  const items = season.ok
    ? season.data.institutions.filter((i) => !isBucket(i.slug)).map((i) => ({
        slug: i.slug,
        name: i.name_bn,
        nameEn: i.name_en,
        short: i.short,
        aliases: i.aliases,
        logo: logoFor(i),
      }))
    : [];
  return <SearchDialog items={items} />;
}

const MORE = [
  { href: "/compare", label: "Compare" },
  { href: "/circulars", label: "Circulars" },
  { href: "/tools", label: "Tools" },
  { href: "/about", label: "About us" },
];

export default async function RootLayout({ children }: LayoutProps<"/">) {
  const initial = await getApp();
  return (
    <html lang="bn" className={`${head.variable} ${hind.variable}`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
        <noscript>
          <style dangerouslySetInnerHTML={{ __html: noScriptCss }} />
        </noscript>
      </head>
      <body>
        <AppProvider initial={initial}>
          <a href="#main" className="skip-link">
            Skip to content
          </a>
          <div className="shell">
            <div className="sidebar">
              <Brand />
              <nav aria-label="Main menu" className="side-nav">
                <Suspense fallback={<NavLinks variant="side" />}>
                  <ActiveNavLinks variant="side" />
                </Suspense>
              </nav>
            </div>
            <div className="main-col">
              <header className="appbar">
                <Brand />
                <div className="appbar-actions">
                  <Suspense fallback={<span className="icon-btn" aria-hidden="true" />}>
                    <Search />
                  </Suspense>
                  <ThemeToggle />
                </div>
              </header>
              <main id="main" tabIndex={-1} className="page">
                <SiteBody>{children}</SiteBody>
              </main>
              <footer className="site-foot">
                <nav aria-label="More pages" className="flex flex-wrap gap-x-5">
                  {MORE.map((m) => (
                    <IfOn key={m.href} part={m.href}>
                      <Link href={m.href} className="link-row">
                        {m.label}
                      </Link>
                    </IfOn>
                  ))}
                  <ChannelLink className="link-row" />
                </nav>
                <p>আবেদনের আগে অফিসিয়াল বিজ্ঞপ্তি মিলিয়ে নাও।</p>
              </footer>
            </div>
          </div>
          <nav aria-label="Bottom menu" className="dock">
            <Suspense fallback={<NavLinks variant="dock" />}>
              <ActiveNavLinks variant="dock" />
            </Suspense>
          </nav>
          <Toaster />
          <SwRegister />
          <PopupNotice />
        </AppProvider>
      </body>
    </html>
  );
}
