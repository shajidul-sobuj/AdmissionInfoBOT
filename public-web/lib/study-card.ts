import { bnDigits, formatDayBn } from "./dates";
import { topicFrom, type StudyPlan } from "./study";

const dayBn = (iso: string) => {
  const d = formatDayBn(iso);
  return `${d.day} ${d.month}`;
};
export const spanBn = (from: string, to: string) => (from === to ? dayBn(from) : `${dayBn(from)} থেকে ${dayBn(to)}`);

type Row = { when: string; items: { text: string; from: string; done: boolean }[] };

/** The whole plan as it is written on the saved image. */
export function planRows(plan: StudyPlan): Row[] {
  const rows = plan.days.map((d) => ({
    when: spanBn(d.from, d.to),
    items: d.topics.map((t) => ({ text: t.text, from: topicFrom(t), done: !!t.doneOn })),
  }));
  if (plan.revision) rows.push({ when: spanBn(plan.revision.from, plan.revision.to), items: [{ text: "Revision", from: "", done: false }] });
  return rows;
}

const W = 1080;
const PAD = 60;
const TEXT_X = 400;
const LINE = 40;
const GAP = 26;
// Phones refuse to draw a canvas much larger or taller than this.
const MAX_PIXELS = 15_000_000;
const MAX_HEIGHT = 16_000;

function wrap(g: CanvasRenderingContext2D, text: string, max: number): string[] {
  const lines: string[] = [];
  for (const word of text.split(" ")) {
    const last = lines.at(-1);
    if (last !== undefined && g.measureText(`${last} ${word}`).width <= max) lines[lines.length - 1] = `${last} ${word}`;
    else lines.push(word);
  }
  return lines;
}

/** Draws the full plan on white, with a box to tick beside each chapter, so it also prints well. */
export function drawStudyCard(canvas: HTMLCanvasElement, plan: StudyPlan, deadline: string, font: string, site: string) {
  const g = canvas.getContext("2d")!;
  const type = (weight: number, px: number) => (g.font = `${weight} ${px}px ${font}, sans-serif`);
  type(600, 28);
  const rows = planRows(plan).map((r) => ({
    when: wrap(g, r.when, TEXT_X - PAD - 30),
    items: r.items.map((i) => ({ done: i.done, lines: wrap(g, i.from ? `${i.text} (${i.from})` : i.text, W - PAD - TEXT_X - 46) })),
  }));
  const heights = rows.map((r) => Math.max(r.when.length, r.items.reduce((n, i) => n + i.lines.length, 0)) * LINE + GAP);
  const top = 250;
  const H = top + heights.reduce((a, b) => a + b, 0) + 100;
  const scale = Math.min(1, Math.sqrt(MAX_PIXELS / (W * H)), MAX_HEIGHT / H);
  canvas.width = Math.floor(W * scale);
  canvas.height = Math.floor(H * scale);
  g.scale(scale, scale);

  g.fillStyle = "#ffffff";
  g.fillRect(0, 0, W, H);
  g.fillStyle = "#0d3b61";
  g.fillRect(0, 0, W, 210);
  g.fillStyle = "#f2b01e";
  type(700, 30);
  g.fillText("Admission Info Lagbe?", PAD, 65);
  g.fillStyle = "#ffffff";
  type(700, 56);
  g.fillText("আমার পড়ার প্ল্যান", PAD, 130);
  type(600, 28);
  g.fillText(`পরীক্ষা ${formatDayBn(deadline).full}, অধ্যায় বাকি ${bnDigits(plan.left)}টা`, PAD, 180);

  let y = top;
  rows.forEach((r, i) => {
    g.fillStyle = "#0c619a";
    type(700, 28);
    r.when.forEach((l, n) => g.fillText(l, PAD, y + 28 + n * LINE));
    type(600, 28);
    let line = 0;
    for (const item of r.items) {
      const at = y + line * LINE;
      g.strokeStyle = "#5a6b80";
      g.lineWidth = 2.5;
      g.strokeRect(TEXT_X, at + 6, 24, 24);
      if (item.done) {
        g.fillStyle = "#0c619a";
        g.fillRect(TEXT_X + 5, at + 11, 14, 14);
      }
      g.fillStyle = "#12223a";
      item.lines.forEach((l, n) => g.fillText(l, TEXT_X + 46, at + 28 + n * LINE));
      line += item.lines.length;
    }
    y += heights[i];
    g.fillStyle = "#d5dde6";
    g.fillRect(PAD, y - 14, W - PAD * 2, 1.5);
  });
  g.fillStyle = "#4a5a6e";
  type(600, 26);
  g.fillText(`${site}/tools/syllabus`, PAD, H - 40);
}
