import type { Metadata } from "next";
import { IfOn } from "@/components/app-context";
import { PageHead, Section } from "@/components/bits";
import { ADMISSION_TOOLS, STUDY_TOOLS, ToolGrid } from "@/components/tool-grid";

export const metadata: Metadata = {
  title: "Tools",
  description: "মেরিট স্কোর, নেগেটিভ মার্কিং, ছবি রিসাইজ, কাগজের তালিকা ও সিলেবাস প্ল্যানার। সব তোমার ব্রাউজারেই চলে।",
};

export default function ToolsPage() {
  return (
    <>
      <PageHead title="Tools" sub="যেটা দরকার সেটায় চাপো। সব হিসাব তোমার ব্রাউজারেই হয়, কোথাও কিছু পাঠানো হয় না।" />
      <Section title="Admission">
        <ToolGrid tools={ADMISSION_TOOLS} />
      </Section>
      <IfOn part={STUDY_TOOLS.map((t) => t.href)}>
        <Section title="Study">
          <ToolGrid tools={STUDY_TOOLS} />
        </Section>
      </IfOn>
    </>
  );
}
