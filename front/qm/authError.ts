/**
 * A refused login: the API's callback comes back to the page the login left
 * with `?auth_error=<code>` (`qm/api/auth.py`).
 */

import type { LocationQueryValue, RouteLocationNormalized, RouteLocationRaw } from "vue-router";

import { flashOnNextPage, type Flash } from "./flash";

const MESSAGES: Record<string, string> = {
  access_denied: "Connexion annulée.",
  invalid_state: "La connexion a expiré. Réessayez.",
  NOT_A_PLAYER: "La connexion est réservée aux membres du serveur Discord du club. Rejoignez-le, ou vérifiez que vous êtes connecté·e à Discord avec le bon compte.",
  DISCORD_UNAVAILABLE: "Discord ne répond pas pour le moment. Réessayez dans quelques minutes.",
  RATE_LIMITED: "Trop de connexions en peu de temps. Réessayez dans une minute.",
  DISCORD_CODE_REJECTED: "Discord a refusé la connexion. Réessayez.",
};
const DEFAULT = "La connexion a échoué. Réessayez.";

/** The French message of an `auth_error` code. */
export function authErrorMessage(code: LocationQueryValue): string {
  return code && Object.hasOwn(MESSAGES, code) ? MESSAGES[code]! : DEFAULT;
}

/** Set by the API's callback with `NOT_A_PLAYER`, for a minute. */
const REFUSED_COOKIE = "qm_login_refused";

/** The Discord account a login was refused for, and the server's invite. */
interface RefusedLogin {
  name: string | null;
  username: string | null;
  discord_url: string | null;
}

/** Read what the API says of the refused account, once: the cookie is removed. */
function takeRefusedLogin(): RefusedLogin | null {
  const prefix = `${REFUSED_COOKIE}=`;
  const cookie = document.cookie.split("; ").find((pair) => pair.startsWith(prefix));
  if (!cookie) return null;
  document.cookie = `${REFUSED_COOKIE}=; path=/; max-age=0`;
  try {
    return JSON.parse(decodeURIComponent(cookie.slice(prefix.length))) as RefusedLogin | null;
  } catch {
    return null;
  }
}

/** The refused account as Discord shows it: "Zoé (@zoe)". */
function accountLabel({ name, username }: RefusedLogin): string {
  if (!username) return name ?? "";
  return name && name !== username ? `${name} (@${username})` : `@${username}`;
}

/** The message of a login refused to someone who is not a player of the server. */
function notAPlayer(refused: RefusedLogin): Flash {
  const account = accountLabel(refused);
  const flash: Flash = {
    category: "danger",
    message: account
      ? `Vous êtes connecté·e à Discord en tant que ${account}. Ce compte n'est pas joueur sur le serveur Discord du club : rejoignez le serveur, ou vérifiez que vous êtes connecté·e à Discord avec le bon compte.`
      : authErrorMessage("NOT_A_PLAYER"),
  };
  // Nothing but an invite: another site of the domain could have set the cookie.
  const invite = refused.discord_url;
  if (typeof invite === "string" && invite.startsWith("https://discord.gg/")) {
    flash.link = { label: "Rejoindre le serveur Discord", href: invite };
  }
  return flash;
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
  const refused = code === "NOT_A_PLAYER" ? takeRefusedLogin() : null;
  flashOnNextPage(refused ? notAPlayer(refused) : { category: "danger", message: authErrorMessage(code) });
  if (to.meta.requiresAuth) return { path: "/", replace: true };
  return { path: to.path, query, hash: to.hash, replace: true };
}
