/**
 * What an admin preview page (`/apercu/…`) shares: read from the API by its
 * token, never indexed nor cached, a 404 once the link has expired.
 */

/**
 * Fetch a preview and mark the answer as one.
 *
 * @param path - The API path, from the route's token.
 * @returns The preview's data.
 */
export async function usePreview<T>(path: (token: string) => string) {
  const route = useRoute();
  // Taken before the await, which loses the Nuxt context.
  const robots = useResponseHeader("X-Robots-Tag");
  const caching = useResponseHeader("Cache-Control");
  const { data, error } = await usePublicApi<T>(() => path(encodeURIComponent(String(route.params.token))));
  if (error.value) {
    const missing = (error.value as { statusCode?: number }).statusCode === 404;
    throw createError({
      statusCode: missing ? 404 : 500,
      statusMessage: missing ? "Page introuvable" : "Erreur",
      fatal: import.meta.client || !missing,
    });
  }
  robots.value = "noindex, nofollow";
  caching.value = "no-store";
  return data;
}
