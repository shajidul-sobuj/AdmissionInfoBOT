import type { Metadata } from "next";
import { Suspense } from "react";
import { Noto_Sans_Bengali, Tiro_Bangla } from "next/font/google";
import { Nav } from "@/components/nav";
import { SwRegister } from "@/components/sw-register";
import { siteUrl } from "@/lib/site";
import "./globals.css";

const bengali = Noto_Sans_Bengali({
  variable: "--font-bn",
  subsets: ["bengali", "latin"],
  weight: ["400", "600", "700"],
  display: "swap",
});

const tiro = Tiro_Bangla({
  variable: "--font-tiro",
  subsets: ["bengali", "latin"],
  weight: "400",
  display: "swap",
});

export const metadata: Metadata = {
  metadataBase: new URL(siteUrl()),
  title: "ভর্তি তথ্য লাগবে",
  description:
    "বাংলাদেশের বিশ্ববিদ্যালয় ভর্তির যাচাইকৃত তারিখ, টাইমলাইন ও আপডেট এক জায়গায়।",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="bn" className={`${bengali.variable} ${tiro.variable} antialiased`}>
      <body className="min-h-screen pb-20 md:pb-0">
        <Suspense
          fallback={<div aria-hidden="true" className="hidden h-[45px] border-b border-rule bg-surface md:block" />}
        >
          <Nav />
        </Suspense>
        <div className="mx-auto w-full max-w-[680px] px-4 py-6 md:ml-0 md:mr-auto md:px-6">
          {children}
        </div>
        <SwRegister />
      </body>
    </html>
  );
}
