import type { Metadata } from "next";
import { ToolPage } from "@/components/tools/tool-page";
import { FocusTimer } from "@/components/tools/focus-timer";

const TITLE = "Focus timer";
const SUB = "২৫ মিনিট পড়া, ৫ মিনিট বিরতি।";

export const metadata: Metadata = { title: TITLE, description: SUB };

export default function Page() {
  return (
    <ToolPage page="/tools/timer" title={TITLE} sub={SUB}>
      <FocusTimer />
    </ToolPage>
  );
}
