/**
 * Same-origin proxy to QuestMaster's public site API, for the reads a page
 * makes after hydration: `/_api/public/…` → `<apiBase>/public/…`. Only the
 * anonymous `/public/` endpoints are reachable, only by GET, and without the
 * visitor's cookies (the API never needs them).
 */
import { joinURL } from "ufo";

export default defineEventHandler((event) => {
  const url = getRequestURL(event);
  const path = url.pathname.replace(/^\/_api/, "");
  if (!path.startsWith("/public/") || path.includes("..")) {
    throw createError({ statusCode: 404, statusMessage: "Not found" });
  }
  const { apiBase } = useRuntimeConfig(event);
  return proxyRequest(event, `${joinURL(apiBase, path)}${url.search}`, {
    headers: { cookie: "", authorization: "" },
  });
});
