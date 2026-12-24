/** Source rectangle that covers a target aspect ratio, centred (center-cover crop). */
export function coverRect(
  srcW: number,
  srcH: number,
  dstW: number,
  dstH: number,
): { sx: number; sy: number; sw: number; sh: number } {
  const srcRatio = srcW / srcH;
  const dstRatio = dstW / dstH;
  if (srcRatio > dstRatio) {
    const sw = srcH * dstRatio;
    return { sx: (srcW - sw) / 2, sy: 0, sw, sh: srcH };
  }
  const sh = srcW / dstRatio;
  return { sx: 0, sy: (srcH - sh) / 2, sw: srcW, sh };
}

function toBlob(canvas: HTMLCanvasElement, quality: number): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("toBlob failed"))), "image/jpeg", quality);
  });
}

/**
 * JPEG quality search from 0.92 down to 0.3 (step 0.05) until size <= maxKb*1024;
 * if none fits, the smallest result.
 */
export async function fitToKb(canvas: HTMLCanvasElement, maxKb: number): Promise<Blob> {
  const limit = maxKb * 1024;
  let smallest: Blob | null = null;
  for (let q = 0.92; q >= 0.3 - 1e-9; q -= 0.05) {
    const blob = await toBlob(canvas, Math.max(q, 0.3));
    if (blob.size <= limit) return blob;
    if (!smallest || blob.size < smallest.size) smallest = blob;
  }
  return smallest as Blob;
}
