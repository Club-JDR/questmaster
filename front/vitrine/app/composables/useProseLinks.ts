/**
 * Links inside rendered content (`v-html`) are plain anchors: follow the
 * in-site ones through the router, as a `NuxtLink` would, instead of
 * reloading the page. Left to the browser: other sites, media files
 * (`/media/`, downloads), anchors in the same page, new-tab clicks.
 */

/**
 * The router path a click on rendered content should navigate to.
 *
 * @param event - The click.
 * @param origin - The site's origin (`location.origin`).
 * @param currentPath - The page's path, for same-page anchors.
 * @returns The path (with query and hash), or null to let the browser follow it.
 */
export function inSiteTarget(event: MouseEvent, origin: string, currentPath: string): string | null {
  if (event.defaultPrevented || event.button !== 0) return null;
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return null;
  const anchor = (event.target as Element | null)?.closest?.("a");
  if (!anchor || anchor.hasAttribute("download")) return null;
  if (anchor.target && anchor.target !== "_self") return null;
  const raw = anchor.getAttribute("href");
  if (!raw || raw.startsWith("#")) return null;
  const url = new URL(raw, `${origin}${currentPath}`);
  if (url.origin !== origin || url.pathname.startsWith("/media/")) return null;
  if (url.pathname === currentPath && url.hash) return null;
  return `${url.pathname}${url.search}${url.hash}`;
}

/**
 * A click handler for an element holding rendered content.
 *
 * @returns The handler, to bind with `@click`.
 */
export function useProseLinks(): (event: MouseEvent) => Promise<void> {
  const route = useRoute();
  return async (event: MouseEvent) => {
    const target = inSiteTarget(event, window.location.origin, route.path);
    if (target === null) return;
    event.preventDefault();
    await navigateTo(target);
  };
}
