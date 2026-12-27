/** Only logos shipped with the dashboard (public/logos) are shown; any other stored value is ignored. (Same rule as public-web/lib/logos.ts.) */
export function localLogo(url: string | null | undefined): string | null {
  return url && /^\/logos\/[a-z0-9-]+\.(png|jpg|svg)$/.test(url) ? url : null;
}

// Shipped logos of universities whose database row has no logo yet.
const BY_SLUG: Record<string, string> = {
  aaub: "/logos/aaub.png",
  agri: "/logos/agri_gst.svg",
  aiub: "/logos/aiub.png",
  aust: "/logos/aust.png",
  bmu: "/logos/bmu.png",
  bou: "/logos/bou.png",
  ckruet: "/logos/ckruet.svg",
  college: "/logos/college.svg",
  dcu: "/logos/dcu.png",
  diu: "/logos/diu.png",
  ewu: "/logos/ewu.png",
  gst: "/logos/gst.svg",
  iut: "/logos/iut.png",
  jkkniu: "/logos/jkkniu.png",
  mist: "/logos/mist.png",
  pust: "/logos/pust.png",
  sau: "/logos/sau.png",
  ulab: "/logos/ulab.png",
};

export function logoFor(inst: { slug: string; logo_url: string | null }): string | null {
  return localLogo(inst.logo_url) ?? BY_SLUG[inst.slug] ?? null;
}
