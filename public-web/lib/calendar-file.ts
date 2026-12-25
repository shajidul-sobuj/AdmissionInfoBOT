import type { MyDate } from "./catalog";
import { examStartMs, formatTimeBn } from "./dates";
import { buildIcs, type IcsRow } from "./ics";

export function saveBlob(blob: Blob, name: string) {
  const href = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = href;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(href), 1000);
}

/** Calendar entries; an application range also gets one on its closing day, so its reminder comes in time. */
export function icsRows(dates: MyDate[]): IcsRow[] {
  return dates.flatMap((d) => {
    const row = {
      uid: `${d.key}@admission-info-lagbe`,
      date: d.date,
      endDate: d.endDate,
      title: d.event,
      url: d.url,
      note: formatTimeBn(d.time),
      startMs: d.endDate ? null : examStartMs(d.date, d.time),
    };
    if (!d.closes || !d.endDate) return [row];
    return [row, { ...row, uid: `${d.key}-end@admission-info-lagbe`, date: d.endDate, endDate: null, title: d.closes }];
  });
}

/** Downloads the dates as an .ics file for the phone's calendar app. */
export function downloadIcs(dates: MyDate[], name: string) {
  saveBlob(new Blob([buildIcs(icsRows(dates), new Date())], { type: "text/calendar;charset=utf-8" }), name);
}

export async function canvasBlob(canvas: HTMLCanvasElement, type: "image/png" | "image/jpeg"): Promise<Blob> {
  const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done, type, 0.9));
  if (!blob) throw new Error("no image");
  return blob;
}
