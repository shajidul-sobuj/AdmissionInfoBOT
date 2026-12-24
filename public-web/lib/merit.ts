export type MeritInput = {
  ssc: number;
  hsc: number;
  sscWeight: number;
  hscWeight: number;
  exam: number | null;
};

function checkGpa(name: string, v: number) {
  if (!Number.isFinite(v) || v < 0 || v > 5) throw new RangeError(`${name} must be between 0 and 5`);
}

function checkWeight(name: string, v: number) {
  if (!Number.isFinite(v) || v < 0) throw new RangeError(`${name} must not be negative`);
}

/** Generic helper: ssc*sscWeight + hsc*hscWeight + exam marks, rounded to 2 decimals. */
export function meritScore(input: MeritInput): number {
  checkGpa("ssc", input.ssc);
  checkGpa("hsc", input.hsc);
  checkWeight("sscWeight", input.sscWeight);
  checkWeight("hscWeight", input.hscWeight);
  const total = input.ssc * input.sscWeight + input.hsc * input.hscWeight + (input.exam ?? 0);
  return Math.round(total * 100) / 100;
}
