/**
 * A refused login: the API's callback comes back to the page the login left
 * with `?auth_error=<code>` (`qm/api/auth.py`).
 */

import type { LocationQueryValue, RouteLocationNormalized, RouteLocationRaw } from "vue-router";

import { flashOnNextPage } from "./flash";

const MESSAGES: Record<string, string> = {
  access_denied: "Connexion annulée.",
  invalid_state: "La connexion a expiré. Réessayez.",
  NOT_A_PLAYER: "La connexion est réservée aux membres du serveur Discord du club.",
  DISCORD_UNAVAILABLE: "Discord ne répond pas pour le moment. Réessayez dans quelques minutes.",
  RATE_LIMITED: "Trop de connexions en peu de temps. Réessayez dans une minute.",
  DISCORD_CODE_REJECTED: "Discord a refusé la connexion. Réessayez.",
};
const DEFAULT = "La connexion a échoué. Réessayez.";

/** The French message of an `auth_error` code. */
export function authErrorMessage(code: LocationQueryValue): string {
  return code && Object.hasOwn(MESSAGES, code) ? MESSAGES[code]! : DEFAULT;
}

/**
 * Router guard: turn `?auth_error` into a message and drop it from the URL.
 *
 * A members' page sends to the dashboard instead: sending the visitor back to
 * the login would loop, Discord answering the same thing without asking.
 *
 * @param to - The route being entered.
 * @returns Where to go instead, or true when the login reported nothing.
 */
export function explainAuthError(to: RouteLocationNormalized): true | RouteLocationRaw {
  const { auth_error: error, ...query } = to.query;
  if (error === undefined) return true;
  const code = Array.isArray(error) ? (error[0] ?? null) : error;
  flashOnNextPage({ category: "danger", message: authErrorMessage(code) });
  if (to.meta.requiresAuth) return { path: "/", replace: true };
  return { path: to.path, query, hash: to.hash, replace: true };
}
