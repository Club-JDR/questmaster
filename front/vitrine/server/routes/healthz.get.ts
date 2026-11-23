/** Liveness probe for Docker and the reverse proxy (no API call). */
export default defineEventHandler(() => ({ status: "ok" }));
