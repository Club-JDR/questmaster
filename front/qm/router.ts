import { createRouter, createWebHistory, type RouteLocationNormalized, type Router } from "vue-router";

import { loginUrl, useSession } from "@shared/composables/useSession";

import { explainAuthError } from "./authError";
import { routes } from "./routes";

/**
 * Members-only pages (`meta.requiresAuth`): an anonymous visitor is sent to the
 * Discord login, which comes back to the page.
 *
 * @param to - The route being entered.
 * @param redirect - Leaves the app for a URL (the default navigates away).
 * @returns Whether the navigation may go on.
 */
export async function requireLogin(
  to: RouteLocationNormalized,
  redirect: (url: string) => void = (url) => window.location.assign(url),
): Promise<boolean> {
  if (!to.meta.requiresAuth) return true;
  const { session, ready } = useSession();
  await ready;
  if (session.status === "authenticated") return true;
  redirect(loginUrl(to.fullPath));
  return false;
}

/** The app's router (HTML5 history). */
export function makeRouter(): Router {
  const router = createRouter({ history: createWebHistory(), routes });
  router.beforeEach(explainAuthError);
  router.beforeEach((to) => requireLogin(to));
  return router;
}
