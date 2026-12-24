/** Only logos shipped in public/logos are shown; any other stored value is ignored. (Same rule as dashboard/lib/logos.ts.) */
export function localLogo(url: string | null | undefined): string | null {
  return url && /^\/logos\/[a-z0-9-]+\.(png|jpg|svg)$/.test(url) ? url : null;
}
