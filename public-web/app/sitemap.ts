import type { MetadataRoute } from "next";
import { isBucket } from "@/lib/catalog";
import { getApp, getSeason } from "@/lib/data";
import { siteUrl } from "@/lib/site";

const STATIC_PATHS = ["/", "/timeline", "/universities", "/updates", "/compare", "/circulars", "/tools", "/tools/merit", "/tools/marks", "/tools/photo", "/tools/documents", "/tools/syllabus", "/tools/timer", "/about"];

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const base = siteUrl();
  const [season, { app }] = await Promise.all([getSeason(), getApp()]);
  const slugs = season.ok ? season.data.institutions.map((i) => i.slug).filter((s) => !isBucket(s)) : [];
  return [
    ...STATIC_PATHS.filter((p) => !app.hidden.includes(p)).map((p) => ({ url: `${base}${p === "/" ? "" : p}` })),
    ...slugs.map((s) => ({ url: `${base}/u/${encodeURIComponent(s)}` })),
  ];
}
