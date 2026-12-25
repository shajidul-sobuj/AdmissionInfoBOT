import type { Metadata } from "next";
import { Mail, Send } from "lucide-react";
import { PageHead } from "@/components/bits";
import { CHANNEL_URL } from "@/components/empty-state";

export const metadata: Metadata = {
  title: "About us",
  description: "Admission Info Lagbe? কারা চালায়, তথ্য কোথা থেকে আসে, তোমার তথ্য কোথায় থাকে।",
};

const TEXT = [
  {
    title: "Who we are",
    body: "Admission Info Lagbe? একটি স্বাধীন শিক্ষার্থী-সহায়ক উদ্যোগ। কোনো বিশ্ববিদ্যালয় বা সরকারি প্রতিষ্ঠানের সাইট এটা নয়।",
  },
  {
    title: "Where the data comes from",
    body: "আমাদের টেলিগ্রাম বট অফিসিয়াল ভর্তি পোর্টাল ও বিজ্ঞপ্তি নিয়মিত পড়ে। যাচাই করা তারিখ আর নিয়ম একই ডেটাবেজ থেকে চ্যানেলে আর এই সাইটে আসে, পাশে সূত্রও থাকে। তারিখ বদলালে আগের তারিখটাও দেখানো হয়।",
  },
  {
    title: "How eligibility works",
    body: "বিজ্ঞপ্তিতে লেখা বিভাগ আর জিপিএর শর্ত মিলিয়ে হিসাব হয়। বিষয়ভিত্তিক গ্রেড বা বাছাইয়ের মতো শর্ত থাকলে “Conditional” দেখায়। শেষ কথা সবসময় অফিসিয়াল বিজ্ঞপ্তি।",
  },
  {
    title: "Your privacy",
    body: "জিপিএ, সেভ করা তালিকা, ডেডলাইন আর পড়ার হিসাব শুধু তোমার ব্রাউজারে থাকে। আমাদের কাছে আসে না। ছবি রিসাইজও তোমার ফোনেই হয়, কোথাও আপলোড হয় না। “Profile” পেজ থেকে সব মুছে ফেলতে পারো।",
  },
];

export default function AboutPage() {
  return (
    <>
      <PageHead title="About us" />
      <div className="max-w-prose">
        {TEXT.map((t) => (
          <section key={t.title} className="mb-6">
            <h2 className="mb-1 text-lg font-semibold">{t.title}</h2>
            <p>{t.body}</p>
          </section>
        ))}
        <h2 className="mb-2 text-lg font-semibold">Contact</h2>
        <p className="mb-3">ভুল চোখে পড়লে জানাও, ঠিক করে দেব।</p>
        <div className="flex flex-wrap gap-2">
          <a href={CHANNEL_URL} target="_blank" rel="noopener noreferrer" className="btn btn-primary">
            <Send aria-hidden="true" />
            Telegram channel
          </a>
          <a href="mailto:admissioninfolagbe@gmail.com" className="btn">
            <Mail aria-hidden="true" />
            admissioninfolagbe@gmail.com
          </a>
        </div>
      </div>
    </>
  );
}
