"use client";

import Link from "next/link";
import { IfOn } from "../app-context";
import { bnDigits } from "@/lib/dates";
import { useChecked } from "@/lib/use-checked";

const GROUPS = [
  {
    title: "Application",
    items: [
      ["roll", "SSC ও HSC-র রোল, রেজিস্ট্রেশন নম্বর, বোর্ড আর পাসের সাল"],
      ["photo", "আবেদনের মাপে রঙিন ছবি"],
      ["sign", "আবেদনের মাপে স্বাক্ষরের ছবি"],
      ["phone", "নিজের চালু মোবাইল নম্বর"],
      ["quota", "কোটার কাগজ (কোটা থাকলে)"],
      ["fee", "ফি জমার রসিদ বা ট্রানজেকশন নম্বর"],
      ["copy", "জমা দেওয়া আবেদনের কপি"],
    ],
  },
  {
    title: "Exam day",
    items: [
      ["admit", "প্রবেশপত্রের প্রিন্ট"],
      ["hsc-card", "HSC-র মূল প্রবেশপত্র বা রেজিস্ট্রেশন কার্ড"],
      ["pen", "কালো কালির বলপয়েন্ট কলম, একটার বেশি"],
      ["seat", "কেন্দ্র, ভবন আর আসন নম্বর আগেই দেখে রাখা"],
      ["ban", "ফোন, ক্যালকুলেটর বা ঘড়ি নেওয়া যাবে কি না, দেখে নেওয়া"],
    ],
  },
  {
    title: "Admission",
    items: [
      ["marks", "SSC ও HSC-র মূল নম্বরপত্র"],
      ["cert", "SSC ও HSC-র সনদ বা প্রশংসাপত্র"],
      ["photos", "পাসপোর্ট সাইজের কয়েক কপি ছবি"],
      ["nid", "জন্মসনদ বা জাতীয় পরিচয়পত্রের কপি"],
      ["copies", "সব কাগজের ফটোকপি"],
    ],
  },
];

export function DocumentChecklist() {
  const { checked, toggle } = useChecked();
  return GROUPS.map((g) => (
    <section key={g.title} className="card card-pad" aria-label={g.title}>
      <div className="section-head">
        <h2 className="text-lg font-semibold">{g.title}</h2>
        <span className="muted">
          {bnDigits(g.items.filter(([id]) => checked.includes(id)).length)}/{bnDigits(g.items.length)} done
        </span>
      </div>
      <ul>
        {g.items.map(([id, text]) => (
          <li key={id}>
            <label className="flex min-h-11 items-center gap-3">
              <input type="checkbox" className="check" checked={checked.includes(id)} onChange={() => toggle(id)} />
              <span className={checked.includes(id) ? "text-muted line-through" : ""}>{text}</span>
            </label>
          </li>
        ))}
      </ul>
      {g.title === "Application" && (
        <IfOn part="/tools/photo">
          <Link href="/tools/photo" className="link link-row">
            Resize photo & signature
          </Link>
        </IfOn>
      )}
    </section>
  ));
}
