import { bnDigits, formatDayBn, formatTimeBn } from "./dates";
import type { ExamInput } from "./my-exams";

const MAX = 10;
type Line = { date: string; title: string; time: string };

/** What the share image says: at most ten exams, then how many are left. Never the GPA. */
export function shareLines(exams: ExamInput[]): { lines: Line[]; more: string | null } {
  return {
    lines: exams.slice(0, MAX).map((e) => ({
      date: e.date,
      title: e.unitName ? `${e.name}, ${e.unitName}` : e.name,
      time: [e.endDate ? `${formatDayBn(e.endDate).full} পর্যন্ত` : null, formatTimeBn(e.time)].filter(Boolean).join(", "),
    })),
    more: exams.length > MAX ? `আরও ${bnDigits(exams.length - MAX)}টি` : null,
  };
}

function fit(g: CanvasRenderingContext2D, text: string, max: number): string {
  if (g.measureText(text).width <= max) return text;
  const chars = [...text];
  while (chars.length > 1 && g.measureText(`${chars.join("")}…`).width > max) chars.pop();
  return `${chars.join("")}…`;
}

/** Draws the 1080 by 1350 routine image. `font` is the display family; `site` is the address shown. */
export function drawShareCard(canvas: HTMLCanvasElement, exams: ExamInput[], font: string, site: string) {
  const W = (canvas.width = 1080);
  const H = (canvas.height = 1350);
  const g = canvas.getContext("2d")!;
  const { lines, more } = shareLines(exams);
  const type = (weight: number, px: number) => (g.font = `${weight} ${px}px ${font}, sans-serif`);
  const box = (x: number, y: number, w: number, h: number, fill: string) => {
    g.fillStyle = fill;
    g.beginPath();
    g.roundRect(x, y, w, h, 24);
    g.fill();
  };

  g.fillStyle = "#0d3b61";
  g.fillRect(0, 0, W, H);
  g.fillStyle = "#f2b01e";
  type(700, 34);
  g.fillText("Admission Info Lagbe?", 80, 110);
  g.fillStyle = "#ffffff";
  type(700, 70);
  g.fillText("আমার ভর্তি পরীক্ষার রুটিন", 80, 205);

  const top = 260;
  const rowH = Math.min(150, (H - top - 170) / Math.max(lines.length, 1));
  lines.forEach((l, i) => {
    const y = top + i * rowH;
    const h = rowH - 14;
    const d = formatDayBn(l.date);
    box(80, y, W - 160, h, "#1b4a72");
    box(80, y, 150, h, "#ffffff");
    g.textAlign = "center";
    g.fillStyle = "#12223a";
    type(700, Math.min(52, h * 0.44));
    g.fillText(d.day, 155, y + h * 0.5);
    g.fillStyle = "#0f6aa6";
    type(700, Math.min(28, h * 0.26));
    g.fillText(d.month, 155, y + h * 0.83);
    g.textAlign = "left";
    g.fillStyle = "#ffffff";
    type(600, Math.min(40, h * 0.36));
    g.fillText(fit(g, l.title, W - 380), 262, y + h * 0.46);
    g.fillStyle = "#d5e4f2";
    type(600, Math.min(28, h * 0.27));
    g.fillText(l.time ? `${d.weekday}, ${l.time}` : d.weekday, 262, y + h * 0.82);
  });

  type(600, 30);
  g.fillStyle = "#ffffff";
  if (more) g.fillText(more, 80, H - 115);
  g.fillText(`তোমার রুটিন বানাও: ${site}`, 80, H - 60);
}
