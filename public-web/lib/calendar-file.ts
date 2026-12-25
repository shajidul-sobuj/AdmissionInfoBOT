import type { MyDate } from "./catalog";
import { examStartMs } from "./dates";
import { buildIcs } from "./ics";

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

/** Downloads the dates as an .ics file for the phone's calendar app. */
export function downloadIcs(dates: MyDate[], name: string) {
  const rows = dates.map((d) => ({
    uid: `${d.key}@admission-info-lagbe`,
    date: d.date,
    endDate: d.endDate,
    title: d.title,
    url: d.url,
    startMs: d.endDate ? null : examStartMs(d.date, d.time),
  }));
  saveBlob(new Blob([buildIcs(rows, new Date())], { type: "text/calendar;charset=utf-8" }), name);
}
