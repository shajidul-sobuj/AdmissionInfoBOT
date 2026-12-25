export type IcsRow = {
  uid: string;
  date: string;
  endDate: string | null;
  title: string;
  url: string | null;
  /** Extra text for the entry. */
  note?: string | null;
  /** Known start in epoch ms; without it the event covers the whole day. */
  startMs?: number | null;
};

const ymd = (iso: string) => iso.replaceAll("-", "");

function dayAfter(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d + 1)).toISOString().slice(0, 10);
}

function esc(text: string): string {
  return text
    .replaceAll("\\", "\\\\")
    .replaceAll(";", "\\;")
    .replaceAll(",", "\\,")
    .replace(/\r\n|\r|\n/g, "\\n");
}

const encoder = new TextEncoder();

/** RFC 5545 line folding: at most 75 octets per line, never inside a character. */
function fold(line: string): string {
  const parts: string[] = [];
  let cur = "";
  let bytes = 0;
  let limit = 75;
  for (const ch of line) {
    const n = encoder.encode(ch).length;
    if (bytes + n > limit) {
      parts.push(cur);
      cur = "";
      bytes = 0;
      limit = 74; // continuation lines start with one space
    }
    cur += ch;
    bytes += n;
  }
  parts.push(cur);
  return parts.join("\r\n ");
}

function stamp(now: Date): string {
  return now.toISOString().replace(/[-:]/g, "").replace(/\.\d{3}/, "");
}

export function buildIcs(rows: IcsRow[], now: Date): string {
  const lines = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//Admission Info Lagbe//BN",
    "CALSCALE:GREGORIAN",
    "METHOD:PUBLISH",
  ];
  for (const r of rows) {
    lines.push(
      "BEGIN:VEVENT",
      `UID:${r.uid}`,
      `DTSTAMP:${stamp(now)}`,
      ...(r.startMs
        ? [`DTSTART:${stamp(new Date(r.startMs))}`]
        : [
            `DTSTART;VALUE=DATE:${ymd(r.date)}`,
            `DTEND;VALUE=DATE:${ymd(dayAfter(r.endDate ?? r.date))}`,
          ]),
      `SUMMARY:${esc(r.title)}`,
    );
    if (r.note) lines.push(`DESCRIPTION:${esc(r.note)}`);
    if (r.url) lines.push(`URL:${r.url}`);
    for (const trigger of r.startMs ? ["-P1D", "-PT2H"] : ["-P1D"]) {
      lines.push(
        "BEGIN:VALARM",
        "ACTION:DISPLAY",
        `DESCRIPTION:${esc(r.title)}`,
        `TRIGGER:${trigger}`,
        "END:VALARM",
      );
    }
    lines.push("END:VEVENT");
  }
  lines.push("END:VCALENDAR");
  return lines.map(fold).join("\r\n") + "\r\n";
}
