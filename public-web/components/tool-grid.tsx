import Link from "next/link";
import { IfOn } from "./app-context";
import { Calculator, CalendarHeart, CircleCheck, ClipboardList, FileText, ImageDown, ListChecks, Scale, SquareMinus, Timer } from "lucide-react";

const tool = (href: string, title: string, text: string, Icon: typeof Timer) => ({ href, title, text, Icon });

export const ADMISSION_TOOLS = [
  tool("/plan", "Check eligibility", "জিপিএ দিয়ে দেখো কোথায় আবেদন করতে পারবে", CircleCheck),
  tool("/tools/merit", "Merit score", "জিপিএ আর পরীক্ষার নম্বর মিলিয়ে মোট", Calculator),
  tool("/tools/marks", "Negative marking", "ভুলের নম্বর কেটে কত পাবে", SquareMinus),
  tool("/tools/photo", "Photo resize", "আবেদনের মাপে ছবি ও স্বাক্ষর", ImageDown),
  tool("/tools/documents", "Document checklist", "আবেদন, পরীক্ষা আর ভর্তিতে যা যা লাগে", ClipboardList),
  tool("/compare", "Compare", "দুই ভার্সিটি পাশাপাশি", Scale),
  tool("/circulars", "Circulars", "অফিসিয়াল নোটিশ খোঁজো", FileText),
  tool("/plan#routine", "My routine", "সেভ করা ভার্সিটির পরীক্ষা এক জায়গায়", CalendarHeart),
];

export const STUDY_TOOLS = [
  tool("/tools/syllabus", "Study planner", "কোন অধ্যায় বাকি, কবে কোনটা পড়বে", ListChecks),
  tool("/tools/timer", "Focus timer", "২৫ মিনিট পড়া, ৫ মিনিট বিরতি", Timer),
];

export function ToolGrid({ tools }: { tools: typeof ADMISSION_TOOLS }) {
  return (
    <div className="tool-grid">
      {tools.map(({ href, title, text, Icon }) => (
        <IfOn key={href} part={href}>
          <Link href={href} className="tool-tile">
            <span className="tool-ic">
              <Icon aria-hidden="true" />
            </span>
            <span>
              <b>{title}</b>
              <span>{text}</span>
            </span>
          </Link>
        </IfOn>
      ))}
    </div>
  );
}
