import { bnDigits, formatDayBn } from "./dates";
import { canvasBlob } from "./calendar-file";
import { imagePdf } from "./pdf";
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

/** Lines no wider than `max`; a single word wider than that (a pasted link) is cut. */
export function wrap(g: CanvasRenderingContext2D, text: string, max: number): string[] {
  const lines: string[] = [];
  for (const word of text.split(" ")) {
    const last = lines.at(-1);
    if (last !== undefined && g.measureText(`${last} ${word}`).width <= max) lines[lines.length - 1] = `${last} ${word}`;
    else {
      let rest = word;
      while (g.measureText(rest).width > max) {
        const chars = [...rest];
        let n = chars.length - 1;
        while (n > 1 && g.measureText(chars.slice(0, n).join("")).width > max) n--;
        lines.push(chars.slice(0, n).join(""));
        rest = chars.slice(n).join("");
      }
      lines.push(rest);
    }
  }
  return lines;
}

type Block = { when: string[]; lines: string[]; done: boolean; first: boolean; height: number };

/** Splits the rows over pages with `room` for each; a day cut in two repeats its date on the next page. */
function paginate(g: CanvasRenderingContext2D, plan: StudyPlan, room: (page: number) => number): Block[][] {
  const pages: Block[][] = [[]];
  let left = room(0);
  for (const r of planRows(plan)) {
    const when = wrap(g, r.when, TEXT_X - PAD - 30);
    r.items.forEach((item, i) => {
      const lines = wrap(g, item.from ? `${item.text} (${item.from})` : item.text, W - PAD - TEXT_X - 46);
      const end = i === r.items.length - 1 ? GAP : 0;
      let first = i === 0;
      let height = Math.max(first ? when.length : 0, lines.length) * LINE + end;
      if (height > left && pages[pages.length - 1].length > 0) {
        first = true;
        height = Math.max(when.length, lines.length) * LINE + end;
        pages.push([]);
        left = room(pages.length - 1);
      }
      pages[pages.length - 1].push({ when, lines, done: item.done, first, height });
      left -= height;
    });
  }
  return pages;
}

const HEAD = 250;
const FOOT = 100;

/** Draws the plan on white, with a box to tick beside each chapter. `pageH` null means one long picture. */
export function studyPages(canvas: HTMLCanvasElement, plan: StudyPlan, deadline: string, font: string, site: string, pageH: number | null) {
  const g = canvas.getContext("2d")!;
  const type = (weight: number, px: number) => (g.font = `${weight} ${px}px ${font}, sans-serif`);
  type(600, 28);
  const pages = paginate(g, plan, (n) => (pageH === null ? Infinity : pageH - FOOT - (n === 0 ? HEAD : PAD)));

  function draw(n: number) {
    const blocks = pages[n];
    const top = n === 0 ? HEAD : PAD;
    const H = pageH ?? top + blocks.reduce((a, b) => a + b.height, 0) + FOOT;
    const scale = pageH ? 1.5 : Math.min(1, Math.sqrt(MAX_PIXELS / (W * H)), MAX_HEIGHT / H);
    canvas.width = Math.floor(W * scale);
    canvas.height = Math.floor(H * scale);
    g.scale(scale, scale);
    g.fillStyle = "#ffffff";
    g.fillRect(0, 0, W, H);

    if (n === 0) {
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
    }

    let y = top;
    blocks.forEach((b, i) => {
      if (b.first) {
        if (i > 0) {
          g.fillStyle = "#d5dde6";
          g.fillRect(PAD, y - 14, W - PAD * 2, 1.5);
        }
        g.fillStyle = "#0c619a";
        type(700, 28);
        b.when.forEach((l, k) => g.fillText(l, PAD, y + 28 + k * LINE));
      }
      g.strokeStyle = "#5a6b80";
      g.lineWidth = 2.5;
      g.strokeRect(TEXT_X, y + 6, 24, 24);
      if (b.done) {
        g.fillStyle = "#0c619a";
        g.fillRect(TEXT_X + 5, y + 11, 14, 14);
      }
      g.fillStyle = "#12223a";
      type(600, 28);
      b.lines.forEach((l, k) => g.fillText(l, TEXT_X + 46, y + 28 + k * LINE));
      y += b.height;
    });

    g.fillStyle = "#4a5a6e";
    type(600, 26);
    g.fillText(`${site}/tools/syllabus`, PAD, H - 40);
    if (pages.length > 1) {
      g.textAlign = "right";
      g.fillText(`${bnDigits(n + 1)}/${bnDigits(pages.length)}`, W - PAD, H - 40);
      g.textAlign = "left";
    }
  }
  return { count: pages.length, draw };
}

/** 1080 wide at the shape of A4 paper. */
const A4 = 1528;

export async function studyPdf(plan: StudyPlan, deadline: string, font: string, site: string): Promise<Blob> {
  const canvas = document.createElement("canvas");
  const { count, draw } = studyPages(canvas, plan, deadline, font, site, A4);
  const pages = [];
  for (let n = 0; n < count; n++) {
    draw(n);
    const jpeg = await canvasBlob(canvas, "image/jpeg");
    pages.push({ bytes: new Uint8Array(await jpeg.arrayBuffer()), width: canvas.width, height: canvas.height });
  }
  return imagePdf(pages);
}

export function studyImage(plan: StudyPlan, deadline: string, font: string, site: string): Promise<Blob> {
  const canvas = document.createElement("canvas");
  studyPages(canvas, plan, deadline, font, site, null).draw(0);
  return canvasBlob(canvas, "image/png");
}
