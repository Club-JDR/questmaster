/**
 * Liveness probe for Docker, the reverse proxy and UptimeRobot (no API call).
 * GET or HEAD: uptime checkers ask with HEAD, which a `.get.ts` route answers with a 404.
 */
export default defineEventHandler((event) => {
  assertMethod(event, "GET", true);
  return { status: "ok" };
});
