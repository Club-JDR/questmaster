/**
 * What server-rendered pages give for free and a client-side router must redo
 * (WCAG 2.4.2, 2.4.3, 4.1.3): a `<title>` per route, focus moved to the new
 * page's main heading, and the change announced to screen readers.
 */

import { nextTick } from "vue";
import type { Router } from "vue-router";

export const APP_NAME = "QuestMaster";

let navigated = false;

/**
 * Whether the visitor went from a page to another since the app loaded: a
 * content that replaces the page then takes the focus, as a new page would.
 */
export function hasNavigated(): boolean {
  return navigated;
}

/** The page title: "QuestMaster - <page>". */
export function pageTitle(title: string | undefined): string {
  return title ? `${APP_NAME} - ${title}` : APP_NAME;
}

/**
 * Wire title, focus and announcement to a router.
 *
 * The first navigation is a normal page load: the browser already starts at
 * the top, so only the title is set. Query-only changes (filters) keep focus
 * where the user is.
 *
 * @param router - The app's router.
 * @param announce - Writes a message to the app's live region.
 */
export function installRouteA11y(router: Router, announce: (message: string) => void): void {
  let initial = true;
  router.afterEach(async (to, from, failure) => {
    if (failure) return;
    const title = to.meta.title as string | undefined;
    document.title = pageTitle(title);
    if (initial) {
      initial = false;
      return;
    }
    if (to.path === from.path) return;
    navigated = true;
    await nextTick();
    const heading = document.querySelector<HTMLElement>("main h1");
    if (heading) {
      heading.tabIndex = -1;
      // The scroll position is the router's business (front/qm/scroll.ts).
      heading.focus({ preventScroll: true });
    }
    announce(`Page chargée : ${title ?? APP_NAME}`);
  });
}
