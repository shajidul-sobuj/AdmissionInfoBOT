import { expect, it } from "vitest";
import { imagePdf } from "./pdf";

it("imagePdf makes one A4 page per picture, with an index that points at the right bytes", async () => {
  const jpeg = (n: number) => ({ bytes: new Uint8Array([0xff, 0xd8, n, 0xff, 0xd9]), width: 1080, height: 1528 });
  const blob = imagePdf([jpeg(1), jpeg(2)]);
  expect(blob.type).toBe("application/pdf");
  const text = Buffer.from(await blob.arrayBuffer()).toString("latin1");
  expect(text.startsWith("%PDF-1.4")).toBe(true);
  expect(text.trimEnd().endsWith("%%EOF")).toBe(true);
  expect(text).toContain("/Count 2");
  expect(text.match(/\/MediaBox \[0 0 595 842\]/g)).toHaveLength(2);
  const xref = Number(text.match(/startxref\n(\d+)/)![1]);
  expect(text.slice(xref, xref + 4)).toBe("xref");
  const offsets = [...text.slice(xref).matchAll(/^(\d{10}) 00000 n/gm)].map((m) => Number(m[1]));
  expect(offsets).toHaveLength(8);
  offsets.forEach((o, i) => expect(text.slice(o).startsWith(`${i + 1} 0 obj`)).toBe(true));
});
