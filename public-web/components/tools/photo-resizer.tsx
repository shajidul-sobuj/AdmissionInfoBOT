"use client";

import { useEffect, useState } from "react";
import { Download, ImageDown } from "lucide-react";
import { bnDigits } from "@/lib/dates";
import { toAscii } from "@/lib/plan";
import { coverRect, fitToKb } from "@/lib/resize";
import { Field } from "./field";

type Preset = { key: string; label: string; w: number; h: number; kb: number };

const PRESETS: Preset[] = [
  { key: "photo", label: "ছবি ৩০০×৩০০ (১০০ কেবি)", w: 300, h: 300, kb: 100 },
  { key: "sign", label: "স্বাক্ষর ৩০০×৮০ (৬০ কেবি)", w: 300, h: 80, kb: 60 },
  { key: "custom", label: "নিজের মাপ", w: 0, h: 0, kb: 0 },
];

type Out = { url: string; kb: number; w: number; h: number; over: boolean; name: string };

function intIn(text: string, min: number, max: number): number | null {
  const t = toAscii(text).trim();
  if (!/^\d+$/.test(t)) return null;
  const n = Number(t);
  return n >= min && n <= max ? n : null;
}

export function PhotoResizer() {
  const [file, setFile] = useState<File | null>(null);
  const [presetKey, setPresetKey] = useState("photo");
  const [cw, setCw] = useState("");
  const [ch, setCh] = useState("");
  const [ckb, setCkb] = useState("");
  const [submitted, setSubmitted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [out, setOut] = useState<Out | null>(null);

  // Revoke the previous result URL when it is replaced and on unmount.
  useEffect(() => {
    return () => {
      if (out) URL.revokeObjectURL(out.url);
    };
  }, [out]);

  const isCustom = presetKey === "custom";
  const preset = PRESETS.find((p) => p.key === presetKey)!;
  const size = isCustom
    ? { w: intIn(cw, 16, 4000), h: intIn(ch, 16, 4000), kb: intIn(ckb, 5, 2000) }
    : { w: preset.w, h: preset.h, kb: preset.kb };

  async function run(e: React.FormEvent) {
    e.preventDefault();
    setSubmitted(true);
    setMessage(null);
    if (!file) {
      setMessage("আগে একটি ছবি বেছে নিন।");
      return;
    }
    if (size.w === null || size.h === null || size.kb === null) return;
    setBusy(true);
    try {
      const bmp = await createImageBitmap(file);
      const canvas = document.createElement("canvas");
      canvas.width = size.w;
      canvas.height = size.h;
      const ctx = canvas.getContext("2d");
      if (!ctx) throw new Error("no canvas");
      ctx.fillStyle = "#ffffff"; // JPEG has no transparency
      ctx.fillRect(0, 0, size.w, size.h);
      const r = coverRect(bmp.width, bmp.height, size.w, size.h);
      ctx.drawImage(bmp, r.sx, r.sy, r.sw, r.sh, 0, 0, size.w, size.h);
      bmp.close();
      const blob = await fitToKb(canvas, size.kb);
      setOut({
        url: URL.createObjectURL(blob),
        kb: blob.size / 1024,
        w: size.w,
        h: size.h,
        over: blob.size > size.kb * 1024,
        name: `${(file.name.replace(/\.[^.]+$/, "") || "photo").slice(0, 40)}-${size.w}x${size.h}.jpg`,
      });
    } catch {
      setOut(null);
      setMessage("এই ফাইলটি ছবি হিসেবে খোলা গেল না। অন্য একটি JPG বা PNG দিন।");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="rounded-lg border border-rule bg-surface p-4" aria-labelledby="photo-h">
      <h2 id="photo-h" className="text-lg font-bold">
        ছবি ও স্বাক্ষর রিসাইজ
      </h2>
      <p className="text-sm text-muted">ছবি কোথাও আপলোড হয় না — সবকিছু তোমার ব্রাউজারেই হয়।</p>
      <form onSubmit={run} noValidate className="mt-3">
        <label htmlFor="photo-file" className="text-sm text-muted">
          ছবি বেছে নিন
        </label>
        <input
          id="photo-file"
          type="file"
          accept="image/*"
          onChange={(e) => {
            setFile(e.target.files?.[0] ?? null);
            setMessage(null);
          }}
          className="mt-1 block min-h-11 w-full rounded border border-rule bg-surface px-3 py-2 text-base"
        />
        <fieldset className="mt-3">
          <legend className="mb-1 text-sm text-muted">মাপ</legend>
          <div className="flex flex-wrap gap-2">
            {PRESETS.map((p) => (
              <button
                key={p.key}
                type="button"
                aria-pressed={presetKey === p.key}
                onClick={() => setPresetKey(p.key)}
                className={`min-h-11 rounded-full border px-4 text-base ${
                  presetKey === p.key
                    ? "border-brand bg-brand font-semibold text-surface"
                    : "border-rule bg-surface text-ink hover:border-brand"
                }`}
              >
                {p.label}
              </button>
            ))}
          </div>
        </fieldset>
        {isCustom && (
          <div className="mt-3 grid grid-cols-3 gap-3">
            <Field label="প্রস্থ (পিক্সেল)" value={cw} onChange={setCw} error={size.w === null ? "১৬ থেকে ৪০০০" : null} submitted={submitted} inputMode="numeric" />
            <Field label="উচ্চতা (পিক্সেল)" value={ch} onChange={setCh} error={size.h === null ? "১৬ থেকে ৪০০০" : null} submitted={submitted} inputMode="numeric" />
            <Field label="সর্বোচ্চ কেবি" value={ckb} onChange={setCkb} error={size.kb === null ? "৫ থেকে ২০০০" : null} submitted={submitted} inputMode="numeric" />
          </div>
        )}
        <button
          type="submit"
          disabled={busy}
          className="mt-4 inline-flex min-h-11 items-center gap-2 rounded-full bg-brand px-5 font-semibold text-surface disabled:opacity-50"
        >
          <ImageDown size={20} aria-hidden="true" />
          {busy ? "তৈরি হচ্ছে…" : "রিসাইজ করুন"}
        </button>
      </form>
      <div role="status" className="mt-3">
        {message && <p className="text-danger">{message}</p>}
        {out && (
          <div>
            {/* eslint-disable-next-line @next/next/no-img-element -- local blob preview */}
            <img src={out.url} alt="রিসাইজ করা ছবির প্রিভিউ" width={out.w} height={out.h} className="max-w-full rounded border border-rule" />
            <p className="mt-2">
              {bnDigits(out.w)}×{bnDigits(out.h)} পিক্সেল · {bnDigits(out.kb.toFixed(1))} কেবি
            </p>
            {out.over && (
              <p className="text-danger">এই মাপে সীমার মধ্যে আনা গেল না। ছোট মাপ বা সরল ছবি দিয়ে আবার চেষ্টা করুন।</p>
            )}
            <a
              href={out.url}
              download={out.name}
              className="mt-2 inline-flex min-h-11 items-center gap-2 rounded-full border border-brand px-5 font-semibold text-brand"
            >
              <Download size={20} aria-hidden="true" />
              JPEG ডাউনলোড
            </a>
          </div>
        )}
      </div>
    </section>
  );
}
