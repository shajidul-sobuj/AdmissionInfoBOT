/** NFC, lower case, without spaces, dots or hyphens, so "K. U" finds "KU". */
const fold = (s: string) => s.normalize("NFC").toLowerCase().replace(/[\s.\-]/g, "");

export function matchUni(
  q: string,
  u: { name: string; nameEn: string | null; short: string | null; aliases: string[] },
): boolean {
  const needle = fold(q);
  return !needle || [u.name, u.nameEn, u.short, ...u.aliases].some((s) => s && fold(s).includes(needle));
}
