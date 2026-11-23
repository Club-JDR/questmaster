/**
 * The last resort for errors nothing caught: logged with the route, and a
 * generic message on the page instead of a click that does nothing.
 */

import type { App } from "vue";
import type { Router } from "vue-router";

import { flashNow } from "./flash";

export const UNEXPECTED_ERROR =
  "Une erreur inattendue est survenue. Réessayez, ou rechargez la page si le problème persiste.";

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
