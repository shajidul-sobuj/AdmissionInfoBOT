import type { Metadata } from "next";
import { ToolPage } from "@/components/tools/tool-page";
import { DocumentChecklist } from "@/components/tools/document-checklist";

const TITLE = "Document checklist";
const SUB = "সাধারণত যা যা লাগে। টিক শুধু এই ব্রাউজারে থাকে। শেষে নিজের ভার্সিটির বিজ্ঞপ্তি মিলিয়ে নাও।";

export const metadata: Metadata = { title: TITLE, description: SUB };

export default function Page() {
  return (
    <ToolPage page="/tools/documents" title={TITLE} sub={SUB}>
      <DocumentChecklist />
    </ToolPage>
  );
}
