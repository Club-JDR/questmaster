/**
 * Media library files, when no reverse proxy serves `/media/` (local stack,
 * CI): read from `NUXT_MEDIA_ROOT` (the `media_data` volume, mounted
 * read-only). Unset in production, where the proxy answers first.
 *
 * Only the converted WebP images and PDF documents the admin writes are
 * served; PDFs are downloaded rather than displayed. Files are immutable
 * (UUID names).
 */
import { createReadStream } from "node:fs";
import { stat } from "node:fs/promises";
import { resolve, sep } from "node:path";

const TYPES: Record<string, string> = { ".webp": "image/webp", ".pdf": "application/pdf" };
const MAX_AGE = 365 * 24 * 3600;

export default defineEventHandler(async (event) => {
  const { mediaRoot } = useRuntimeConfig(event);
  // Stored names are plain ASCII (date folders, UUIDs): anything else is unknown.
  const relative = getRouterParam(event, "path") ?? "";
  if (!/^[\w./-]+$/.test(relative)) throw createError({ statusCode: 404, statusMessage: "Not found" });
  const extension = relative.slice(relative.lastIndexOf(".")).toLowerCase();
  const type = TYPES[extension];
  if (!mediaRoot || !type) throw createError({ statusCode: 404, statusMessage: "Not found" });

  const root = resolve(mediaRoot);
  const file = resolve(root, relative);
  if (!file.startsWith(root + sep)) throw createError({ statusCode: 404, statusMessage: "Not found" });
  const info = await stat(file).catch(() => null);
  if (!info?.isFile()) throw createError({ statusCode: 404, statusMessage: "Not found" });

  setResponseHeaders(event, {
    "Content-Type": type,
    "Content-Length": String(info.size),
    "Cache-Control": `public, max-age=${MAX_AGE}, immutable`,
    "X-Content-Type-Options": "nosniff",
    ...(extension === ".pdf" ? { "Content-Disposition": "attachment" } : {}),
  });
  return sendStream(event, createReadStream(file));
});
