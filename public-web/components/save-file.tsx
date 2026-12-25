"use client";

import { useState } from "react";
import { FileDown, ImageDown } from "lucide-react";
import { saveBlob } from "@/lib/calendar-file";

type Props = {
  /** Makes the file with the given font family. */
  make: (font: string) => Promise<Blob>;
  fileName: string;
  label: string;
};

/** Makes a picture or PDF in the browser, then shares it or saves it. */
export function SaveFile({ make, fileName, label }: Props) {
  const [message, setMessage] = useState("");
  const Icon = fileName.endsWith(".pdf") ? FileDown : ImageDown;

  async function save() {
    setMessage("তৈরি হচ্ছে…");
    try {
      const family = getComputedStyle(document.documentElement).getPropertyValue("--font-head").trim();
      // Canvas does not trigger font loading by itself. Only the first family is asked for: the
      // generated fallback is local("Arial"), and loading it fails on phones without Arial.
      const own = family.split(",")[0];
      await Promise.allSettled([600, 700].map((w) => document.fonts.load(`${w} 40px ${own}`, "ভর্তি পরীক্ষা ১২ A")));
      const blob = await make(family);
      const file = new File([blob], fileName, { type: blob.type });
      if (navigator.canShare?.({ files: [file] })) {
        await navigator.share({ files: [file] });
        setMessage("");
      } else {
        saveBlob(blob, file.name);
        setMessage("নামানো হয়েছে");
      }
    } catch (err) {
      setMessage((err as Error).name === "AbortError" ? "" : "বানানো গেল না। আবার চেষ্টা করো।");
    }
  }

  return (
    <>
      <button type="button" className="btn" onClick={save}>
        <Icon aria-hidden="true" />
        {label}
      </button>
      <span role="status" className="muted self-center">
        {message}
      </span>
    </>
  );
}
