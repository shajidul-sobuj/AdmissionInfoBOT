import type { Metadata } from "next";
import { FocusTimer } from "@/components/tools/focus-timer";
import { MeritHelper } from "@/components/tools/merit-helper";
import { PhotoResizer } from "@/components/tools/photo-resizer";
import { SyllabusChecklist } from "@/components/tools/syllabus-checklist";

export const metadata: Metadata = {
  title: "টুলস · ভর্তি তথ্য লাগবে",
  description: "মেধাস্কোর হিসাব, ছবি ও স্বাক্ষর রিসাইজ, ফোকাস টাইমার ও সিলেবাস চেকলিস্ট — সবই তোমার ব্রাউজারে।",
};

export default function ToolsPage() {
  return (
    <main>
      <h1 className="text-3xl font-bold">টুলস</h1>
      <p className="mt-1 text-muted">ভর্তির প্রস্তুতির ছোট ছোট সহায়ক। কিছুই সার্ভারে পাঠানো হয় না।</p>
      <div className="mt-6 flex flex-col gap-4">
        <MeritHelper />
        <PhotoResizer />
        <FocusTimer />
        <SyllabusChecklist />
      </div>
    </main>
  );
}
