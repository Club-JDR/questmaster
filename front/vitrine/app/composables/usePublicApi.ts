/**
 * Reads of QuestMaster's anonymous public site API (`/api/v1/public/`).
 *
 * Rendering on the server, the API is called directly (`apiBase`, inside the
 * stack); in the browser, through the site's own `/_api/` proxy, so every
 * request stays same-origin. Response types are the OpenAPI schemas
 * (`front/shared/api/schema.d.ts`): an API change that breaks a page fails
 * the site's type check.
 */
import type { components } from "@shared/api/schema";

export type Site = components["schemas"];

/** Where `/public/…` paths are fetched from, on this side of the render. */
export function publicApiBase(): string {
  return import.meta.server ? useRuntimeConfig().apiBase : "/_api";
}

/**
 * Fetch a public API path, server-side on the first render (its result then
 * rides in the page payload) and on the client after a navigation.
 *
 * Keyed by the path alone: Nuxt's own key hashes the `baseURL` too, which
 * differs between server and browser, so the browser would never find the
 * rendered data and fetch it again (an error page over a cached page when the
 * API is down).
 *
 * @param path - `/public/…` path, or a getter when it follows the route.
 * @returns Nuxt's `useFetch` result.
 */
export function usePublicApi<T>(path: string | (() => string)) {
  return useFetch<T>(path, { baseURL: publicApiBase(), key: () => `public:${toValue(path)}` });
}

const NO_LAYOUT: Site["PublicLayout"] = {
  menu: [],
  discord_url: null,
  questmaster_url: "",
  donation_url: null,
  association_html: "",
  membership: null,
};

/**
 * The menu and links every page shows, fetched once per visit.
 *
 * Never fails: error pages must render even when the API is down (the menu is
 * then empty and the Discord links hidden).
 *
 * @returns The layout, as a ref.
 */
export async function useSiteLayout() {
  const { data } = await useFetch<Site["PublicLayout"]>("/public/layout/", {
    baseURL: publicApiBase(),
    key: "site-layout",
    default: () => NO_LAYOUT,
  });
  return computed(() => data.value ?? NO_LAYOUT);
}

function statusOf(error: unknown): number | undefined {
  return (error as { statusCode?: number } | null)?.statusCode;
}

/**
 * Answer a failed content read: a moved URL redirects (the site's
 * redirections, kept in the CMS), anything else missing is a 404.
 *
 * @param error - The `useFetch` error.
 * @returns The redirection, when one matches; throws the error page otherwise.
 */
export async function answerMissing(error: unknown) {
  if (statusOf(error) !== 404) {
    throw createError({ statusCode: 500, statusMessage: "Erreur", fatal: true });
  }
  // Everything needing the Nuxt context is taken before the await, which loses it.
  const nuxtApp = useNuxtApp();
  const path = useRoute().path;
  const event = useRequestEvent();
  const target = await $fetch<Site["PublicRedirect"]>("/public/redirect/", {
    baseURL: publicApiBase(),
    query: { path },
  }).catch(() => null);
  if (target) {
    // Never kept in the page cache (`routeRules`): each serving is counted by the API.
    // (h3's setResponseHeader is a server auto-import only: not defined in app code.)
    event?.node.res.setHeader("cache-control", "no-store");
    return nuxtApp.runWithContext(() =>
      navigateTo(target.target_url, {
        redirectCode: target.status_code,
        external: /^https?:\/\//.test(target.target_url),
        replace: true,
      }),
    );
  }
  // Fatal only in the browser (shows the error page): on the server every 404
  // renders it anyway, and Nitro logs a stack trace for each fatal error.
  throw createError({
    statusCode: 404,
    statusMessage: "Page introuvable",
    fatal: import.meta.client,
  });
}
