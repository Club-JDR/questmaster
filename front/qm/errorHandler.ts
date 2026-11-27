/**
 * The last resort for errors nothing caught: logged with the route, and a
 * generic message on the page instead of a click that does nothing. A piece of
 * code that could not be loaded (a tab opened before a deploy asking for a bundle
 * that is gone) offers to reload the page instead.
 */

import type { App } from "vue";
import type { Router } from "vue-router";

import { flashNow } from "./flash";

export const UNEXPECTED_ERROR =
  "Une erreur inattendue est survenue. Réessayez, ou rechargez la page si le problème persiste.";
export const NEW_VERSION =
  "Une partie de la page n'a pas pu être chargée : une nouvelle version de QuestMaster est sans doute en ligne.";

// What Chromium, Firefox and WebKit say when a lazy import fails, and Vite of a CSS preload.
const STALE_CODE =
  /dynamically imported module|Importing a module script failed|Unable to preload CSS/i;

/** Whether an error is code that could not be loaded (new version, network). */
export function isStaleCode(error: unknown): boolean {
  return error instanceof Error && STALE_CODE.test(error.message);
}

/**
 * Catch what escapes the components (render, hooks, event handlers) and the
 * promises nobody awaits. To call before mounting the app.
 *
 * @param app - The Vue app.
 * @param router - Its router: a page that could not be loaded has its own
 *     message (`PageLoadError.vue`), and is left to it.
 * @param target - Where unhandled rejections are raised.
 * @returns Stops listening.
 */
export function installErrorHandler(
  app: App,
  router: Router,
  target: EventTarget = window,
): () => void {
  const navigationErrors = new WeakSet<object>();
  const stopRouter = router.onError((error) => {
    if (error instanceof Object) navigationErrors.add(error);
  });

  function report(error: unknown, origin: string): void {
    if (error instanceof Object && navigationErrors.has(error)) return;
    if (isStaleCode(error)) {
      console.warn(`Code missing on ${router.currentRoute.value.fullPath} (${origin})`, error);
      // A plain link: a full load also fetches the current version of the app.
      const href = router.currentRoute.value.fullPath;
      flashNow({ category: "warning", message: NEW_VERSION, link: { label: "Recharger la page", href } });
      return;
    }
    console.error(`Unexpected error on ${router.currentRoute.value.fullPath} (${origin})`, error);
    flashNow({ category: "danger", message: UNEXPECTED_ERROR });
  }

  app.config.errorHandler = (error, _instance, info) => report(error, info);

  function onRejection(event: Event): void {
    // Logged here, with the route: not once more by the browser.
    event.preventDefault();
    report((event as PromiseRejectionEvent).reason, "unhandled rejection");
  }
  target.addEventListener("unhandledrejection", onRejection);

  return () => {
    stopRouter();
    target.removeEventListener("unhandledrejection", onRejection);
  };
}
