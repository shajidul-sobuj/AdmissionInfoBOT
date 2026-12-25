import type { Metadata } from "next";
import { ToolPage } from "@/components/tools/tool-page";
import { PhotoResizer } from "@/components/tools/photo-resizer";

const TITLE = "Photo resize";
const SUB = "আবেদনের মাপে ছবি ও স্বাক্ষর বানাও। ছবি কোথাও আপলোড হয় না, পুরো কাজ তোমার ফোনেই হয়।";

export const metadata: Metadata = { title: TITLE, description: SUB };

export default function Page() {
  return (
    <ToolPage page="/tools/photo" title={TITLE} sub={SUB}>
      <PhotoResizer />
    </ToolPage>
  );
}
