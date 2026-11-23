/**
 * Site URLs end with a slash (`/faq/`, `/actualites/ag/`), as on the Flask
 * site: a page path without one is redirected (301) to it, so each page has a
 * single URL. Files (a dot in the last segment), Nuxt's own `/_…` paths and
 * the health check are left alone.
 */
const UNTOUCHED = new Set(["/healthz"]);

export default defineEventHandler((event) => {
  if (event.method !== "GET" && event.method !== "HEAD") return;
  const url = getRequestURL(event);
  const path = url.pathname;
  if (path.endsWith("/") || path.startsWith("/_") || UNTOUCHED.has(path)) return;
  const last = path.slice(path.lastIndexOf("/") + 1);
  if (last.includes(".")) return;
  return sendRedirect(event, `${path}/${url.search}`, 301);
});
