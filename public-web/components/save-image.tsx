"use client";

import { useState } from "react";
import { ImageDown } from "lucide-react";
import { saveBlob } from "@/lib/calendar-file";

type Props = {
  /** Draws on the canvas with the given font family. */
  draw: (canvas: HTMLCanvasElement, font: string) => void;
  fileName: string;
  label?: string;
};

/** Makes an image in the browser, then shares it or saves it as a PNG. */
export function SaveImage({ draw, fileName, label = "Save as image" }: Props) {
  const [message, setMessage] = useState("");

  async function make() {
    setMessage("ছবি তৈরি হচ্ছে…");
    try {
      const family = getComputedStyle(document.documentElement).getPropertyValue("--font-head").trim();
      // Canvas does not trigger font loading by itself. Only the first family is asked for: the
      // generated fallback is local("Arial"), and loading it fails on phones without Arial.
      const own = family.split(",")[0];
      await Promise.allSettled([600, 700].map((w) => document.fonts.load(`${w} 40px ${own}`, "ভর্তি পরীক্ষা ১২ A")));
      const canvas = document.createElement("canvas");
      draw(canvas, family);
      const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done, "image/png"));
      if (!blob) throw new Error("no image");
      const file = new File([blob], fileName, { type: "image/png" });
      if (navigator.canShare?.({ files: [file] })) {
        await navigator.share({ files: [file] });
        setMessage("");
      } else {
        saveBlob(blob, file.name);
        setMessage("ছবি নামানো হয়েছে");
      }
    } catch (err) {
      setMessage((err as Error).name === "AbortError" ? "" : "ছবি বানানো গেল না। আবার চেষ্টা করো।");
    }
  }

  return (
    <>
      <button type="button" className="btn" onClick={make}>
        <ImageDown aria-hidden="true" />
        {label}
      </button>
      <span role="status" className="muted self-center">
        {message}
      </span>
    </>
  );
}
