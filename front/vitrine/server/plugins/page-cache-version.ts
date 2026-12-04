/**
 * Drops the cached pages when QuestMaster says they changed
 * (`utils/pageCacheVersion.ts`), checked before a page is answered: at most
 * every few seconds, never for build files, media, the API proxy or the probe.
 */
const CHECK_INTERVAL_MS = 5000;
const VERSION_TIMEOUT_MS = 1000;
const NOT_PAGES = /^\/(?:_nuxt|_api|media|brand|healthz)(?:\/|$)/;

export default defineNitroPlugin((nitroApp) => {
  const { apiBase } = useRuntimeConfig();
  const check = watchPageCacheVersion({
    fetchVersion: async () =>
      (
        await $fetch<{ version: string }>("/public/cache-version/", {
          baseURL: apiBase,
          timeout: VERSION_TIMEOUT_MS,
        })
      ).version,
    clear: () => useStorage("cache").clear(),
    intervalMs: CHECK_INTERVAL_MS,
  });

  nitroApp.hooks.hook("request", (event) => {
    if (NOT_PAGES.test(event.path)) return;
    return check(Date.now());
  });
});
