import type { MetadataRoute } from "next";
import { getSeason } from "@/lib/data";
import { siteUrl } from "@/lib/site";

const STATIC_PATHS = ["/", "/timeline", "/universities", "/tools", "/updates"];

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const base = siteUrl();
  const season = await getSeason();
  const slugs = season.ok ? season.data.institutions.map((i) => i.slug) : [];
  return [
    ...STATIC_PATHS.map((p) => ({ url: `${base}${p === "/" ? "" : p}` })),
    ...slugs.map((s) => ({ url: `${base}/u/${encodeURIComponent(s)}` })),
  ];
}
