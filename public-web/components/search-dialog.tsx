"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Search, X } from "lucide-react";
import { matchUni } from "@/lib/search";
import { useSaved } from "@/lib/use-saved";
import { useApp } from "./app-context";
import { Logo } from "./bits";

export type SearchItem = {
  slug: string;
  name: string;
  nameEn: string | null;
  short: string | null;
  aliases: string[];
  logo: string | null;
};

const PAGES = [
  { href: "/compare", name: "Compare", nameEn: "পাশাপাশি তুলনা" },
  { href: "/circulars", name: "Circulars", nameEn: "সার্কুলার লাইব্রেরি নোটিশ বিজ্ঞপ্তি notice pdf" },
  { href: "/tools", name: "Tools", nameEn: "টুলস" },
  { href: "/tools/merit", name: "Merit score", nameEn: "মেরিট স্কোর" },
  { href: "/tools/marks", name: "Negative marking", nameEn: "নেগেটিভ মার্কিং ভুলের নম্বর কাটা" },
  { href: "/tools/photo", name: "Photo resize", nameEn: "ছবি রিসাইজ ছবি ও স্বাক্ষর রিসাইজ signature" },
  { href: "/tools/documents", name: "Document checklist", nameEn: "কাগজপত্র কাগজের তালিকা ডকুমেন্ট" },
  { href: "/tools/syllabus", name: "Study planner", nameEn: "সিলেবাস চেকলিস্ট স্টাডি প্ল্যানার পড়ার রুটিন অধ্যায় HSC syllabus chapter checklist" },
  { href: "/tools/timer", name: "Focus timer", nameEn: "ফোকাস টাইমার" },
  { href: "/about", name: "About us", nameEn: "আমাদের কথা যোগাযোগ contact" },
];

export function SearchDialog({ items }: { items: SearchItem[] }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [q, setQ] = useState("");
  const { plan } = useSaved();
  const { hidden } = useApp();

  function open() {
    setQ("");
    ref.current?.showModal();
  }

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey || ref.current?.open) return;
      const t = e.target as HTMLElement;
      if (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)) return;
      e.preventDefault();
      open();
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  const close = () => ref.current?.close();
  // Saved universities come first, so an empty box already offers the likely ones.
  const isSaved = (i: SearchItem) => plan.saved.includes(i.slug);
  const unis = items
    .filter((i) => matchUni(q, i))
    .sort((a, b) => Number(isSaved(b)) - Number(isSaved(a)))
    .slice(0, 8);
  const pages = PAGES.filter((p) => !hidden.includes(p.href) && matchUni(q, { ...p, short: null, aliases: [] }));

  return (
    <>
      <button type="button" className="icon-btn" onClick={open} aria-label="Search universities">
        <Search aria-hidden="true" />
      </button>
      <dialog ref={ref} aria-labelledby="search-h" onClick={(e) => e.target === ref.current && close()}>
        <div className="sheet-head">
          <h2 id="search-h">Search</h2>
          <button type="button" className="icon-btn" onClick={close} aria-label="Close">
            <X aria-hidden="true" />
          </button>
        </div>
        <label className="search">
          <Search aria-hidden="true" />
          <span className="sr-only">University name</span>
          <input type="search" autoFocus value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Escape" && close()} placeholder="যেমন ঢাবি, KUET, খুলনা" autoComplete="off" />
        </label>
        <div className="list mt-2">
          {unis.map((i) => (
            <Link key={i.slug} href={`/u/${i.slug}`} onClick={close} className="list-row">
              <Logo src={i.logo} name={i.short ?? i.name} size="sm" />
              <span className="list-main list-title">{i.name}</span>
              {isSaved(i) && <span className="list-sub">Saved</span>}
            </Link>
          ))}
          {pages.map((p) => (
            <Link key={p.href} href={p.href} onClick={close} className="list-row">
              <span className="list-main list-title">{p.name}</span>
            </Link>
          ))}
        </div>
        <p role="status" className={unis.length + pages.length ? "sr-only" : "muted p-4"}>
          {unis.length + pages.length ? "" : "এই নামে কিছু পাওয়া যায়নি। অন্য বানানে লিখে দেখো।"}
        </p>
      </dialog>
    </>
  );
}
