/** The XML sitemap of indexable public content. */
import { joinURL } from "ufo";

interface SitemapEntry {
  path: string;
  lastmod: string;
}

function escapeXml(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

export default defineEventHandler(async (event) => {
  assertMethod(event, "GET", true); // HEAD too: crawlers and checkers ask with it
  const { apiBase, public: config } = useRuntimeConfig(event);
  const { items } = await $fetch<{ items: SitemapEntry[] }>(joinURL(apiBase, "/public/sitemap/"));
  const site = config.siteUrl;
  const urls = [
    `  <url><loc>${escapeXml(site)}/</loc></url>`,
    `  <url><loc>${escapeXml(site)}/actualites/</loc></url>`,
    ...items.map(
      (entry) =>
        `  <url><loc>${escapeXml(site + entry.path)}</loc><lastmod>${escapeXml(entry.lastmod)}</lastmod></url>`,
    ),
  ];
  setResponseHeader(event, "Content-Type", "application/xml; charset=utf-8");
  return [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ...urls,
    "</urlset>",
    "",
  ].join("\n");
});
