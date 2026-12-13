/** robots.txt: everything but the previews, and where the sitemap is. GET or HEAD. */
export default defineEventHandler((event) => {
  assertMethod(event, "GET", true);
  const { siteUrl } = useRuntimeConfig(event).public;
  setResponseHeader(event, "Content-Type", "text/plain; charset=utf-8");
  return `User-agent: *\nAllow: /\nDisallow: /apercu/\n\nSitemap: ${siteUrl}/sitemap.xml\n`;
});
