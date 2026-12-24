/** Only logos shipped with the dashboard (public/logos) are shown; any other stored value is ignored. */
export function localLogo(url: string | null | undefined): string | null {
  return url && /^\/logos\/[a-z0-9-]+\.(png|jpg|svg)$/.test(url) ? url : null;
}
