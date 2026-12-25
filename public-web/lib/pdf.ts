/**
 * A PDF with one full-page JPEG per A4 page. Bangla needs letter shaping that only the browser does,
 * so the pages are drawn on a canvas and placed as pictures instead of text.
 */
export function imagePdf(pages: { bytes: Uint8Array<ArrayBuffer>; width: number; height: number }[]): Blob {
  const parts: BlobPart[] = [];
  const offsets: number[] = [];
  let size = 0;
  const put = (part: string | Uint8Array<ArrayBuffer>) => {
    parts.push(part);
    size += part.length; // every string here is ASCII
  };
  const obj = (body: string, stream?: string | Uint8Array<ArrayBuffer>) => {
    offsets.push(size);
    put(`${offsets.length} 0 obj\n${body}\n`);
    if (stream) {
      put("stream\n");
      put(stream);
      put("\nendstream\n");
    }
    put("endobj\n");
  };

  put("%PDF-1.4\n");
  obj("<< /Type /Catalog /Pages 2 0 R >>");
  obj(`<< /Type /Pages /Count ${pages.length} /Kids [${pages.map((_, i) => `${3 + i * 3} 0 R`).join(" ")}] >>`);
  pages.forEach((p, i) => {
    const n = 3 + i * 3;
    const draw = "q 595 0 0 842 0 0 cm /P Do Q";
    obj(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /XObject << /P ${n + 2} 0 R >> >> /Contents ${n + 1} 0 R >>`);
    obj(`<< /Length ${draw.length} >>`, draw);
    obj(
      `<< /Type /XObject /Subtype /Image /Width ${p.width} /Height ${p.height} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${p.bytes.length} >>`,
      p.bytes,
    );
  });
  const xref = size;
  put(`xref\n0 ${offsets.length + 1}\n0000000000 65535 f \n${offsets.map((o) => `${String(o).padStart(10, "0")} 00000 n \n`).join("")}`);
  put(`trailer\n<< /Size ${offsets.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`);
  return new Blob(parts, { type: "application/pdf" });
}
